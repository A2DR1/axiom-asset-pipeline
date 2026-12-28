# Axiom Asset Pipeline

Turn a static 3D model into a floor-aligned prop you can drag into Godot. Build one model, process a directory, or try the included field kit. The offline workflow needs no API key or extra Python packages.

## First run

Use Python 3.10+, Blender 4.3+ with its bundled NumPy, and Godot 4. The reference environment is Linux with Python 3.12, Blender 4.3.2 and Godot 4.8. On macOS put the applications in /Applications or set BLENDER and GODOT to the executables inside their app bundles. Run these commands from the repository root.

```sh
python3 -m axiom doctor
python3 -m axiom studio
```

In Studio, choose **Field kit** and click **Build and verify in Godot**. Click **Open turntable** after the build. Space pauses rotation, Left and Right turn the model, and Up and Down zoom. Drag a trusted GLB into Studio or click **Choose GLB** to process your own prop. Studio calls local tools only. Keep it open while a build runs.

For the same example from a terminal, run the following command.

```sh
python3 -m axiom kit --height 0.44 --verify
```

Expect `AXIOM_OK` and a height of 0.44 m. Open `preview/project.godot` in Godot and press Play. The second sample, `python3 -m axiom demo --verify`, builds a wooden crate.

## Using the result

Copy the complete `build/kit/` folder into a new location such as `res://props/kit/` in your game. Let Godot import the files and drag **prop.tscn** into a scene.

| File | Purpose |
| --- | --- |
| model.glb | Combined mesh with baked transforms, centered footprint and base at zero |
| prop.tscn | Portable scene using a sibling GLB and optional static box collider |
| manifest.json | Source label, checksums, settings, before/after counts, dimensions, skipped textures and verification status |

Keep the GLB beside its scene. The box encloses the whole prop, including gaps. Inspect the silhouette, color, UV seams and how the character moves around it. Check texture filtering under game lighting. Studio's turntable explicitly applies nearest filtering when requested. Game import settings can affect how it looks elsewhere.

## Command line

Use a unique lowercase name starting with a letter. Existing build folders are protected. Set `--out` for another output root and `--height` to override the profile in meters.

```sh
python3 -m axiom build incoming/pack.glb --name pack --provider tripo --profile profiles/stylized.json --height 0.55 --verify
python3 -m axiom batch incoming --profile profiles/stylized.json --verify
```

- **Single builds** use a temporary directory. With `--verify`, a clean Godot project imports the actual scene, checks dimensions, pivot and collider, and only then publishes the folder. It also stages the latest single prop in `preview/assets/`. Keep one preview writer at a time.
- **Batch** processes top-level GLBs in sorted order and uses lowercase filenames without extensions as names. Use unique names. Failed items are reported and the command exits nonzero while retaining successful builds. Batch leaves the turntable alone.
- **Blender only** works without Godot by omitting `--verify`. Use `--preview` to stage a single result without running validation. Only verified builds include `godot_verified: true`.

## Art direction

| Setting | pixel.json (classic) | stylized.json |
| --- | --- | --- |
| Default for | demo, build, batch, meshy | kit, Studio |
| Flat colors | Nearest of 14 colors | Same |
| Color textures | Original | Longest edge up to 128 px, mapped to palette |
| Above 12,000 triangles | Reject | Attempt mesh reduction, then recheck |
| Collider | None | Static box |

Copy a profile and change the JSON to tune these settings. `pixel_side` accepts 0 to disable or 1–1024 to downsample, bounded by `max_texture_side`. An empty palette disables color mapping. Only direct, single-use sRGB base-color image nodes are stylized. Complex linked base colors are counted in the manifest. Normal and roughness maps retain their original pixels. The final maximum texture dimension applies to every map. Original five-key profiles remain valid.

Mesh reduction may lose small details. Keep the original file and compare the result. For a close-up prop, increase the triangle budget or disable `decimate`. The output preserves materials, so one combined mesh can still make several draw calls.

## Input limits

Use trusted self-contained GLB 2.0 files with static triangle meshes and embedded PNG or JPEG images. Export without compression. The preflight checks a subset of glTF and cannot guarantee a safe or valid file. Rigs, animations, morph targets, external resources and compressed primitives are unsupported. Export moving parts separately. The pipeline flattens hierarchy and does not promise to preserve custom shaders, cameras or lights.

## Optional image-to-3D generation

An exported GLB from a hosted generator works with `build` regardless of the provider. The experimental [Meshy CLI 1.x](https://github.com/meshy-dev/meshy-cli) adapter uses the CLI's own authentication. Keep keys and source artwork out of Git. The automated suite uses an offline provider fixture.

Check the estimate first. This command calls the CLI with `--dry-run`.

```sh
python3 -m axiom estimate incoming/pack.png
```

**Paid action.** The following example uploads the reference image and authorizes spending. The limit checks the estimate and cannot guarantee the final bill. Use only with permission to upload the image and spend the credits.

```sh
python3 -m axiom meshy incoming/pack.png --name pack-ai --allow-paid-upload --max-credits 30 --profile profiles/stylized.json --verify
```

Raw downloads remain in a unique job folder even if conversion fails. Check provider history after a timeout. Use `build` on the downloaded GLB to rerun conversion without paying again.

## Development

```sh
python3 -m unittest discover -s tests -v
AXIOM_INTEGRATION=1 python3 -m unittest discover -s tests -v
AXIOM_PYTHON="$(command -v python3)" godot --headless --path studio -- --smoke
```

Integration tests use real Blender and Godot and replace the current preview. The smoke test builds a new field kit under build/. All tests run without paid provider calls.

[MIT](LICENSE) covers this repository's original code, documentation and procedural examples. Check the permissions for third-party artwork and generated models separately.
