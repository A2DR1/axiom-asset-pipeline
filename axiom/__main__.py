"""Run with python3 -m axiom from the project root."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from . import __version__
from .scene import write_scene
from .glb import read_glb, validate_profile

ROOT = Path(__file__).resolve().parents[1]


def tool(name):
    binary = os.environ.get(name.upper()) or shutil.which(name)
    if not binary and name == "godot":
        binary = shutil.which("godot4")
    if binary:
        return binary
    mac = Path(f"/Applications/{name.title()}.app/Contents/MacOS/{name.title()}")
    if mac.is_file():
        return str(mac)
    raise ValueError(f"set {name.upper()} to your {name} executable")


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def run(cmd, timeout=300):
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise ValueError(f"{Path(cmd[0]).name} exited {result.returncode}\n"
                         + (result.stdout + result.stderr)[-1800:])
    if "--headless" in cmd and "ERROR:" in result.stderr:
        raise ValueError("Godot reported errors: " + result.stderr[-1800:])
    return result.stdout


def blender(script, arg):
    run([tool("blender"), "--background", "--factory-startup", "--disable-autoexec",
         "--python-exit-code", "1", "--python", str(ROOT / script), "--", str(arg)])


def image_path(source):
    if not source.is_file() or source.suffix.lower() not in (".png", ".jpg", ".jpeg"):
        raise ValueError("provide a PNG or JPEG file")
    return str(source.resolve())


def estimate(source):
    cmd = [tool("meshy"), "make", image_path(source), "--dry-run", "--format", "json"]
    response = json.loads(run(cmd))
    if not response.get("ok"):
        raise ValueError("Meshy estimate failed")
    print(f"Estimated credits: {response['result']['estimated_credits']}. No task submitted.")


def generate(args, folder):
    if args.command in ("demo", "kit"):
        recipe = "examples/crate.py" if args.command == "demo" else "examples/kit.py"
        source = folder / "sample.glb"
        blender(recipe, source)
        return source, {"provider": "procedural", "recipe": recipe}
    source = args.source
    if args.command == "build":
        return source, {"provider": args.provider}
    if args.command != "meshy" or not getattr(args, "allow_paid_upload", False):
        raise ValueError("paid submission requires --allow-paid-upload")
    # Only this opt-in branch can use cloud credits. Keep raw results on failure.
    if args.max_credits < 1:
        raise ValueError("provide a PNG/JPEG and positive credit estimate cap")
    reference = image_path(source)
    job = Path(tempfile.mkdtemp(prefix="meshy-", dir=folder.parent))
    print(f"Keeping Meshy job in {job}. Do not blindly retry failed submissions.", file=sys.stderr)
    cmd = [tool("meshy"), "make", reference, "-o", str(job),
           "--max-credits", str(args.max_credits), "--format", "json"]
    # Keep JSON stdout separate from progress messages sent to stderr.
    result = json.loads(run(cmd, timeout=1800))
    if not result.get("ok"):
        raise ValueError(f"Meshy failed, check task history and {job}")
    model = job / "model.glb"
    if not model.is_file():
        raise ValueError(f"Meshy response received but no model.glb. Inspect {job} before retrying")
    return model, {
        "provider": "meshy", "reference_sha256": digest(source),
        "task_id": result["result"]["submission"]["task_id"]
    }


def build(args):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", args.name):
        raise ValueError("use a lowercase asset name starting with a letter")
    profile = validate_profile(json.loads(args.profile.read_text()))
    if getattr(args, "height", None) is not None:
        profile = validate_profile({**profile, "height_m": args.height})
    out = args.out.resolve()
    dest = out / args.name
    if dest.exists():
        raise ValueError(f"{dest} already exists. Choose a fresh --name or --out")
    if args.command == "meshy":
        for name in (["blender", "godot"] if args.verify else ["blender"]):
            run([tool(name), "--version"], timeout=25)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out, prefix=".work-") as scratch:
        folder = Path(scratch)
        source, provenance = generate(args, folder)
        shutil.copyfile(source, folder / "input.glb")
        read_glb(folder / "input.glb")
        (folder / "profile.json").write_text(json.dumps(profile))
        blender("axiom/blender_worker.py", folder)
        model = folder / "model.glb"
        read_glb(model)
        info = dict(asset=args.name, pipeline=__version__, source=provenance,
                    input_sha256=digest(folder / "input.glb"), output_sha256=digest(model),
                    profile=profile, metrics=json.loads((folder / "metrics.json").read_text()))
        staged = folder / "ready"
        staged.mkdir()
        model.rename(staged / "model.glb")
        (staged / "manifest.json").write_text(json.dumps(info, indent=2) + "\n")
        write_scene(staged, info)
        if args.verify:
            verify(staged, folder / "check")
            info["godot_verified"] = True
            (staged / "manifest.json").write_text(json.dumps(info, indent=2) + "\n")
        staged.rename(dest)
    print(f"{dest}/model.glb   {info['metrics']['triangles']} triangles")
    return dest


def verify(dest, project):
    # A failed import must never replace an accepted asset or reuse its import cache.
    project.mkdir()
    for file in ("project.godot", "main.tscn", "main.gd"):
        shutil.copyfile(ROOT / "preview" / file, project / file)
    shutil.copytree(dest, project / "assets")
    cmd = [tool("godot"), "--headless", "--path", str(project)]
    run(cmd + ["--import"])
    result = run(cmd + ["--quit-after", "2", "--", "--verify"], timeout=60)
    if "AXIOM_OK" not in result:
        raise ValueError("Godot did not validate the scene. " + result[-500:])
    print(next(line for line in result.splitlines() if "AXIOM_OK" in line))


def preview(dest):
    assets = ROOT / "preview" / "assets"
    assets.mkdir(exist_ok=True)
    for file in ("model.glb", "prop.tscn", "manifest.json"):
        shutil.copyfile(dest / file, assets / file)
    print("Open preview/project.godot and press Play.")


ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.TimeoutExpired)


def batch(args):
    sources = sorted(p for p in args.source.iterdir() if p.is_file() and p.suffix.lower() == ".glb")
    if not sources:
        raise ValueError("no GLBs in source directory")
    failed = []
    for source in sources:
        item = argparse.Namespace(**vars(args))
        item.command, item.name, item.source = "build", source.stem.lower(), source
        try:
            build(item)
        except ERRORS as exc:
            print(f"{source.name}: {exc}", file=sys.stderr)
            failed.append(source.name)
    if failed:
        raise ValueError(f"{len(failed)} of {len(sources)} failed. Successful builds were kept.")


def doctor():
    print(f"Axiom {__version__} | Python {sys.version.split()[0]}")
    missing = []
    for name in ("blender", "godot", "meshy"):
        try:
            binary = tool(name)
            version = run([binary, "--version"], timeout=25).splitlines()[0]
            print(f"{name}: {version} ({binary})")
        except ERRORS as exc:
            if name != "meshy":
                missing.append(name)
            print(f"{name}: {'optional, ' if name == 'meshy' else ''}{exc}")
    if missing:
        raise ValueError("missing required tools: " + ", ".join(missing))


def main():
    cli = argparse.ArgumentParser(description="Build a static GLB prop and its provenance manifest.")
    actions = cli.add_subparsers(dest="command", required=True)
    quote = actions.add_parser("estimate", help="Meshy image estimate only, no submission")
    quote.add_argument("source", type=Path)
    actions.add_parser("doctor", help="check Python, Blender, Godot and optional Meshy")
    actions.add_parser("studio", help="launch the desktop builder in Godot")
    for action, help_text in [
        ("demo", "generate an original field crate locally"),
        ("kit", "generate a textured field kit locally"),
        ("batch", "process a directory of GLBs independently"),
        ("build", "process a self-contained GLB from any provider"),
        ("meshy", "upload an image using Meshy CLI 1.x (paid, experimental)"),
    ]:
        p = actions.add_parser(action, help=help_text)
        if action not in ("demo", "kit"):
            p.add_argument("source", type=Path)
        if action == "meshy":
            p.add_argument("--max-credits", type=int, required=True, help="cap on estimate, not final bill")
            p.add_argument("--allow-paid-upload", required=True, action="store_true")
        if action in ("batch", "build"):
            p.add_argument("--provider", default="local", help="source label recorded in manifest")
        preset = "stylized.json" if action == "kit" else "pixel.json"
        p.add_argument("--profile", type=Path, default=ROOT / "profiles" / preset)
        p.add_argument("--height", type=float, help="override height in meters")
        if action != "batch":
            p.add_argument("--name", default="crate" if action == "demo" else "kit",
                           required=action not in ("demo", "kit"))
            p.add_argument("--preview", action="store_true", help="stage the turntable preview")
        p.add_argument("--out", type=Path, default=ROOT / "build")
        p.add_argument("--verify", action="store_true", help="verify before publishing each prop")
    args = cli.parse_args()
    if args.command == "estimate":
        return estimate(args.source)
    if args.command == "doctor":
        return doctor()
    if args.command == "studio":
        env = dict(os.environ, AXIOM_PYTHON=sys.executable)
        sys.exit(subprocess.call([tool("godot"), "--path", str(ROOT / "studio")], env=env))
    if args.command == "batch":
        return batch(args)
    dest = build(args)
    if args.preview or args.verify:
        preview(dest)


if __name__ == "__main__":
    try:
        main()
    except ERRORS as exc:
        sys.exit(f"axiom: {exc}")
