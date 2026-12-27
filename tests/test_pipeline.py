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
        mock_run.return_value = '{"ok":true,"result":{"submission":{"task_id":"mock"}}}'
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
