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
from .glb import read_glb, validate_profile

ROOT = Path(__file__).resolve().parents[1]


def tool(name):
    binary = os.environ.get(name.upper()) or shutil.which(name)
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
    return result.stdout + result.stderr


def blender(script, arg):
    run([tool("blender"), "--background", "--factory-startup", "--disable-autoexec",
         "--python-exit-code", "1", "--python", str(ROOT / script), "--", str(arg)])


def generate(args, folder):
    if args.command == "demo":
        source = folder / "crate.glb"
        blender("examples/crate.py", source)
        return source, {"provider": "procedural", "recipe": "examples/crate.py"}
    source = args.source
    if args.command == "build":
        return source, {"provider": args.provider}
    # Only this opt-in branch can use cloud credits. Keep raw results on failure.
    if args.max_credits < 1 or not source.is_file() or source.suffix.lower() not in (".png", ".jpg", ".jpeg"):
        raise ValueError("provide a PNG/JPEG and positive credit estimate cap")
    job = Path(tempfile.mkdtemp(prefix="meshy-", dir=folder.parent))
    print(f"Keeping Meshy job in {job}. Do not blindly retry failed submissions.", file=sys.stderr)
    cmd = [tool("meshy"), "make", str(source.resolve()), "-o", str(job),
           "--max-credits", str(args.max_credits), "--format", "json"]
    result = json.loads(run(cmd, timeout=1800))
    if not result.get("ok"):
        raise ValueError(f"Meshy failed, check task history and {job}")
    return job / "model.glb", {
        "provider": "meshy", "reference_sha256": digest(source),
        "task_id": result["result"]["submission"]["task_id"]
    }


def build(args):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,62}", args.name):
        raise ValueError("use a lowercase asset name starting with a letter")
    profile = validate_profile(json.loads(args.profile.read_text()))
    out = args.out.resolve()
    dest = out / args.name
    if dest.exists():
        raise ValueError(f"{dest} already exists. Choose a fresh --name or --out")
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
        staged.rename(dest)
    print(f"{dest}/model.glb   {info['metrics']['triangles']} triangles")
    return dest


def preview(dest, verify):
    project = ROOT / "preview"
    assets = project / "assets"
    assets.mkdir(exist_ok=True)
    shutil.copyfile(dest / "model.glb", assets / "current.glb")
    shutil.copyfile(dest / "manifest.json", assets / "manifest.json")
    if verify:
        cmd = [tool("godot"), "--headless", "--path", str(project)]
        run(cmd + ["--import"])
        result = run(cmd + ["--quit-after", "2", "--", "--verify"], timeout=60)
        if "AXIOM_OK" not in result or "ERROR:" in result:
            raise ValueError("Godot did not validate the scene. " + result[-500:])
        print(next(line for line in result.splitlines() if "AXIOM_OK" in line))
    print("Open preview/project.godot and press Play.")


def main():
    cli = argparse.ArgumentParser(description="Build a static GLB prop and its provenance manifest.")
    actions = cli.add_subparsers(dest="command", required=True)
    for action, help_text in [
        ("demo", "generate an original field crate locally"),
        ("build", "process a self-contained GLB from any provider"),
        ("meshy", "upload an image using Meshy CLI 1.x (paid, experimental)"),
    ]:
        p = actions.add_parser(action, help=help_text)
        if action != "demo":
            p.add_argument("source", type=Path)
        if action == "meshy":
            p.add_argument("--max-credits", type=int, required=True, help="cap on estimate, not final bill")
            p.add_argument("--allow-paid-upload", required=True, action="store_true")
        if action == "build":
            p.add_argument("--provider", default="local", help="source label recorded in manifest")
        p.add_argument("--profile", type=Path, default=ROOT / "profiles/pixel.json")
        p.add_argument("--name", default="crate" if action == "demo" else None, required=action!="demo")
        p.add_argument("--out", type=Path, default=ROOT / "build")
        p.add_argument("--preview", action="store_true", help="replace the preview project's current model")
        p.add_argument("--verify", action="store_true", help="stage preview and check via Godot headless")
    args = cli.parse_args()
    dest = build(args)
    if args.preview or args.verify:
        preview(dest, args.verify)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"axiom: {exc}")
