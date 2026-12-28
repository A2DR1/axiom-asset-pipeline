import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from axiom.__main__ import ROOT, generate
from axiom.glb import read_glb, validate_profile


def fixture(**changes):
    doc = dict(asset={"version":"2.0"}, meshes=[], buffers=[{"byteLength":4}])
    doc.update(changes)
    data = json.dumps(doc).encode()
    data += b" " * (-len(data) % 4)
    header = struct.pack("<4sIII4s", b"glTF", 2, len(data)+32, len(data), b"JSON")
    return header + data + struct.pack("<I4sI", 4, b"BIN\0", 0)


class Pipeline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.out = Path(temp.name)
        self.source = self.out / "test.glb"
        self.profile = json.loads((ROOT / "profiles/pixel.json").read_text())

    def command(self, *args):
        return subprocess.run([sys.executable, "-m", "axiom", *args, "--out", self.out],
                              cwd=ROOT, text=True, capture_output=True)

    def test_container(self):
        self.source.write_bytes(fixture())
        self.assertEqual(read_glb(self.source)["asset"]["version"], "2.0")

    def test_bad_length(self):
        self.source.write_bytes(fixture()[:-1])
        with self.assertRaisesRegex(ValueError, "length"):
            read_glb(self.source)

    def test_external_texture(self):
        self.source.write_bytes(fixture(images=[{"uri":"texture.png"}]))
        with self.assertRaisesRegex(ValueError, "external"):
            read_glb(self.source)

    def test_character_refusal(self):
        for key in ("animations", "skins"):
            self.source.write_bytes(fixture(**{key:[{}]}))
            with self.assertRaisesRegex(ValueError, "character"):
                read_glb(self.source)

    def test_invalid_profiles(self):
        for key, val in [("height_m",0), ("height_m",float("nan")),
                         ("max_triangles",False), ("palette",["red"]), ("nearest",1)]:
            with self.assertRaises(ValueError):
                validate_profile({**self.profile, key:val})

    def test_no_overwrite(self):
        (self.out / "crate").mkdir()
        self.assertIn("already exists", self.command("demo").stderr)

    def test_safe_name(self):
        self.assertIn("lowercase", self.command("demo", "--name", "../outside").stderr)

    def test_paid_gate(self):
        r = self.command("meshy", "a.png", "--name", "a", "--max-credits", "20")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--allow-paid-upload", r.stderr)

    @patch("axiom.__main__.tool", return_value="meshy")
    @patch("axiom.__main__.run")
    def test_meshy_contract_offline(self, mock_run, _tool):
        def respond(cmd, timeout):
            (Path(cmd[cmd.index("-o")+1]) / "model.glb").write_bytes(fixture())
            return '{"ok":true,"result":{"submission":{"task_id":"mock"}}}'
        mock_run.side_effect = respond
        image = self.out / "test.png"
        image.touch()
        model, meta = generate(SimpleNamespace(command="meshy", source=image,
                                max_credits=20, allow_paid_upload=True), self.out / "stage")
        self.assertEqual(model.name, "model.glb")
        self.assertEqual(meta["task_id"], "mock")
        cmd = mock_run.call_args.args[0]
        self.assertEqual(cmd[cmd.index("--max-credits")+1], "20")

    @unittest.skipUnless(os.getenv("AXIOM_INTEGRATION"), "set AXIOM_INTEGRATION=1 for Blender/Godot")
    def test_real_engines(self):
        result = self.command("demo", "--verify")
        self.assertEqual(result.returncode, 0, result.stderr)
        model = self.out / "crate/model.glb"
        self.assertEqual(len(read_glb(model)["meshes"]), 1)
        manifest = json.loads((model.parent / "manifest.json").read_text())
        self.assertEqual(manifest["metrics"]["triangles"], 552)
        profile = self.out / "profile.json"
        profile.write_text(json.dumps({**self.profile, "max_triangles": 100}))
        rejected = self.command("build", model, "--name", "reject", "--profile", profile)
        self.assertIn("exceeds budget", rejected.stderr)
        self.assertFalse((self.out / "reject").exists())
        profile.write_text(json.dumps({**self.profile, "height_m": 1.25}))
        other = self.command("build", model, "--name", "resize", "--profile", profile, "--verify")
        self.assertEqual(other.returncode, 0, other.stderr)
        self.assertIn("1.25", other.stdout)

    def test_profile_compatibility(self):
        old = validate_profile(self.profile)
        self.assertEqual(old["pixel_side"], 0)
        self.assertFalse(old["decimate"])
        self.assertEqual(old["collision"], "none")
        for key, value in [("pixel_side", -1), ("pixel_side", True), ("pixel_side", 1025),
                           ("collision", "solid"), ("decimate", 1), ("extra", "x")]:
            with self.assertRaises(ValueError):
                validate_profile({**self.profile, key: value})

    def test_compressed_or_line_mesh(self):
        for changes in (dict(extensionsUsed=["KHR_draco_mesh_compression"]),
                        dict(meshes=[{"primitives": [{"mode": 1}]}])):
            self.source.write_bytes(fixture(**changes))
            with self.assertRaises(ValueError):
                read_glb(self.source)

    def test_batch_errors(self):
        incoming = self.out / "in"
        incoming.mkdir()
        self.assertIn("no GLBs", self.command("batch", incoming).stderr)
        (incoming / "bad.glb").write_bytes(b"invalid")
        (incoming / "bad name.glb").write_bytes(b"invalid")
        result = self.command("batch", incoming)
        self.assertEqual(result.returncode, 1)
        self.assertIn("2 of 2 failed", result.stderr)
        self.assertFalse((self.out / "bad").exists())

    def test_paid_gate_internal(self):
        with self.assertRaisesRegex(ValueError, "allow-paid-upload"):
            generate(SimpleNamespace(command="meshy", source=self.source), self.out)

    def test_rollback_after_failed_verification(self):
        from axiom.__main__ import build

        def mock_blender(script, folder):
            (folder / "model.glb").write_bytes(fixture())
            (folder / "metrics.json").write_text('{"blender_xyz_m":[1,1,1],"triangles":1}')

        self.source.write_bytes(fixture())
        args = SimpleNamespace(name="probe", out=self.out, command="build", source=self.source,
                               provider="fixture", profile=ROOT / "profiles/pixel.json", verify=True)
        with patch("axiom.__main__.blender", mock_blender), \
                patch("axiom.__main__.verify", side_effect=ValueError("wrong bounds")), \
                self.assertRaisesRegex(ValueError, "wrong bounds"):
            build(args)
        self.assertFalse((self.out / "probe").exists())
        self.assertFalse(list(self.out.glob(".work-*")))
        self.assertEqual(self.source.read_bytes(), fixture())

    @unittest.skipUnless(os.getenv("AXIOM_INTEGRATION"), "requires Blender and Godot")
    def test_field_kit(self):
        result = self.command("kit", "--verify", "--height", ".44")
        self.assertEqual(result.returncode, 0, result.stderr)
        kit = self.out / "kit"
        info = json.loads((kit / "manifest.json").read_text())
        self.assertTrue(info["godot_verified"])
        self.assertEqual(info["metrics"]["textures_mapped"], 1)
        self.assertEqual(info["metrics"]["input_texture_side"], 512)
        self.assertIn('type="BoxShape3D"', (kit / "prop.tscn").read_text())
        doc = read_glb(kit / "model.glb")
        data = (kit / "model.glb").read_bytes()
        start = 28 + struct.unpack_from("<I", data, 12)[0]
        image = doc["bufferViews"][doc["images"][0]["bufferView"]]
        offset = start + image.get("byteOffset", 0)
        self.assertEqual(struct.unpack_from(">II", data, offset+16), (128, 32))
        self.assertEqual(doc["samplers"][0]["magFilter"], 9728)
        incoming = self.out / "in"
        incoming.mkdir()
        (incoming / "smaller.glb").write_bytes(data)
        (incoming / "broken.glb").write_bytes(b"broken")
        preset = self.out / "reduced.json"
        preset.write_text(json.dumps({**info["profile"], "max_triangles": 1050, "pixel_side": 64}))
        result = self.command("batch", incoming, "--profile", preset, "--verify")
        self.assertEqual(result.returncode, 1)
        self.assertIn("1 of 2 failed", result.stderr)
        self.assertFalse((self.out / "broken").exists())
        reduced = json.loads((self.out / "smaller/manifest.json").read_text())
        self.assertTrue(reduced["godot_verified"])
        self.assertGreater(reduced["metrics"]["input_triangles"], 1050)
        self.assertLessEqual(reduced["metrics"]["triangles"], 1050)
        self.assertEqual(reduced["metrics"]["largest_texture_side"], 64)
        self.assertEqual((incoming / "smaller.glb").read_bytes(), data)

    @patch("axiom.__main__.tool", return_value="meshy")
    @patch("axiom.__main__.run")
    def test_estimate_never_submits(self, mock_run, _tool):
        from axiom.__main__ import estimate
        mock_run.return_value = '{"ok":true,"result":{"estimated_credits":22}}'
        image = self.out / "kit.png"
        image.touch()
        estimate(image)
        mock_run.assert_called_once_with(["meshy", "make", str(image.resolve()),
                                          "--dry-run", "--format", "json"])

    @unittest.skipUnless(os.getenv("AXIOM_INTEGRATION") and os.name == "posix",
                         "requires Blender, Godot and executable fixture")
    def test_offline_meshy_to_godot(self):
        # A local executable stands in for the provider. Fail if CLI output is
        # parsed together with logs or if the raw download is lost.
        from axiom.__main__ import blender
        supplier = self.out / "supplier.glb"
        blender("examples/kit.py", supplier)
        client = self.out / "fake-meshy"
        client.write_text("""#!/usr/bin/env python3
import shutil, sys
from pathlib import Path
job = Path(sys.argv[sys.argv.index("-o")+1])
shutil.copyfile(Path(__file__).with_name("supplier.glb"), job / "model.glb")
print('Downloading fixture', file=sys.stderr)
print('{"ok":true,"result":{"submission":{"task_id":"offline-0001"}}}')
""")
        client.chmod(0o700)
        with patch.dict(os.environ, {"MESHY": str(client)}):
            result = self.command("meshy", self.out / "supplier.png", "--name", "medkit",
                                  "--profile", ROOT / "profiles/stylized.json", "--verify",
                                  "--allow-paid-upload", "--max-credits", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        info = json.loads((self.out / "medkit/manifest.json").read_text())
        self.assertEqual(info["source"]["task_id"], "offline-0001")
        self.assertTrue(info["godot_verified"])
        self.assertEqual(next(self.out.glob("meshy-*/model.glb")).read_bytes(), supplier.read_bytes())
