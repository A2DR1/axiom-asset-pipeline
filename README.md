# Axiom Asset Pipeline

Turn a static 3D prop into a consistently sized GLB with a floor-centered pivot, check its geometry and texture budgets, then inspect it in Godot 4. Use any generator that exports a self-contained GLB. The demo runs offline without a Python package install, API key or GPU model.

### First run on macOS

Open Terminal in this directory. Use Python 3.10+, Blender 4.3+ and Godot 4. Tested on Linux with Python 3.12, Blender 4.3.2 and Godot 4.8. The CLI looks on PATH and in the standard Mac application bundles. For renamed or versioned apps, set BLENDER and GODOT to the executable paths inside the apps.

```sh
python3 -m axiom demo --verify
```

This builds an original field crate from primitives, processes it in a fresh Blender session, and imports the result in Godot headless. Look for AXIOM_OK and a height of 0.8 m. Open `preview/project.godot` and press Play for a turntable. Space pauses rotation, Left/Right turn and Up/Down zoom. Use `--preview` in place of `--verify` to stage the asset without running Godot. Omit both for Blender-only builds.

### Try your own prop

Save a static .glb from Tripo, Meshy or Blender under `incoming/`. Use your own assets or ones you have permission to process. Copy `profiles/pixel.json` and set the desired height in meters for the object.

```sh
python3 -m axiom build incoming/pack.glb --name pack --provider tripo --verify
```

Each new name gets a separate directory in `build/` with a model.glb and manifest.json. Existing builds are protected. To repeat, use a new name or output root, e.g. `python3 -m axiom demo --name crate-v2 --verify`. The preview always replaces its local current model and manifest. Keep output outside a live game until reviewed. Copy the accepted GLB into the game's asset directory.

The manifest records hashes, provider label, applied profile, Blender version, source mesh count, triangles, largest image side and dimensions in Blender XYZ (Z up). Godot checks the actual imported bounds with Y up. Inspect edges under movement, size beside a character and colors under game lighting.

### What the pixel profile changes

- It scales uniformly, places the bottom at zero, centers the footprint, bakes object transforms and joins mesh objects into one static prop. Different materials may still require multiple draw calls. Keep moving parts in separate files.
- It maps untextured Principled base colors to the closest palette color in linear RGB. Set palette to an empty list to leave them alone. Textured surfaces retain their source artwork. Nearest sampling is requested in Blender and explicitly applied in the preview when enabled.
- It rejects over-budget inputs without automatic decimation. Edit max_triangles or max_texture_side in a copy of the profile and pass `--profile path/to/copy.json`.
- This is a narrow GLB preflight. Use trusted, self-contained, uncompressed static triangle meshes. External resources, rigs, clips and morph targets are rejected. Cameras, lights, hierarchy and custom material effects are outside the export contract. Keep the source. Character animation, automatic texture restyling and collisions remain future work.

### Optional image generation adapter

The [Meshy CLI](https://github.com/meshy-dev/meshy-cli) 1.x adapter is experimental. Its command contract is tested against a fixture. A live job requires a configured Meshy account and may incur charges. Use `meshy make incoming/pack.png --dry-run --format json` to check an estimate first. The following example **uploads the image and permits spending**. The number is an estimate threshold, not a final billing guarantee.

```sh
python3 -m axiom meshy incoming/pack.png --name pack-ai --allow-paid-upload --max-credits 30 --verify
```

A unique job directory retains the provider download even if validation fails. Check provider history after a timeout. Reuse an existing model.glb with `build` to avoid another charge. The offline commands never call a provider. Pass provider labels without secrets, since they are stored in the manifest.

### Development

```sh
python3 -m unittest discover -s tests -v
AXIOM_INTEGRATION=1 python3 -m unittest discover -s tests -v
```

The integration test requires both engines and replaces the current preview. Start extensions at the GLB boundary. A provider returns a file path and a small provenance dictionary. The shared preflight, Blender worker and Godot verifier handle the rest. Keep provider credentials, art references, proprietary profiles and game assets out of source control.

### License

[MIT](LICENSE) covers this repository's original code and documentation. Check provider terms and asset permissions separately before redistributing any third-party inputs or generated outputs.
