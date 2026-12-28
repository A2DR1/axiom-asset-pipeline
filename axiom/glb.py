"""Small GLB preflight for self-contained static props. No external resources."""
import json
import math
import re
import struct
from pathlib import Path


def read_glb(path):
    path = Path(path)
    with path.open("rb") as stream:
        data = stream.read(20)
        if len(data) != 20:
            raise ValueError("truncated GLB")
        magic, version, total, length, kind = struct.unpack("<4sIII4s", data)
        if (magic, version, kind) != (b"glTF", 2, b"JSON"):
            raise ValueError("expected GLB 2.0 with a JSON chunk")
        if total != path.stat().st_size or length > total - 20 or length % 4:
            raise ValueError("invalid GLB length")
        doc = json.loads(stream.read(length))
        if doc["asset"]["version"] != "2.0":
            raise ValueError("unsupported glTF version")
        if doc.get("animations") or doc.get("skins") or any(
            p.get("targets") for m in doc["meshes"] for p in m["primitives"]
        ):
            raise ValueError("animated, skinned and morph-target meshes require a character pipeline")
        if any("uri" in x for k in ("buffers", "images") for x in doc.get(k, [])):
            raise ValueError("external or URI resources are unsupported, embed them in the GLB")
        if any(p.get("mode", 4) != 4 for m in doc["meshes"] for p in m["primitives"]):
            raise ValueError("only triangle primitives are supported")
        if {"KHR_draco_mesh_compression", "EXT_meshopt_compression",
            "KHR_meshopt_compression", "KHR_texture_basisu"} & set(doc.get("extensionsUsed", [])):
            raise ValueError("export an uncompressed GLB with PNG or JPEG textures")
        header = stream.read(8)
        if len(header) != 8:
            raise ValueError("missing binary chunk")
        size, kind = struct.unpack("<I4s", header)
        if (kind != b"BIN\0" or size % 4 or stream.tell() + size != total
                or len(doc["buffers"]) != 1 or not 0 <= size - doc["buffers"][0]["byteLength"] <= 3):
            raise ValueError("invalid binary chunk")
        return doc


def validate_profile(p):
    defaults = {"decimate": False, "pixel_side": 0, "collision": "none"}
    required = {"height_m", "max_triangles", "max_texture_side", "nearest", "palette"}
    if not isinstance(p, dict) or not required <= p.keys() <= required.union(defaults):
        raise ValueError("see profiles/pixel.json and profiles/stylized.json for valid settings")
    p = {**defaults, **p}
    if type(p["decimate"]) is not bool or p["collision"] not in ("none", "box"):
        raise ValueError("expected boolean decimate and collision set to none or box")
    if type(p["pixel_side"]) is not int or not 0 <= p["pixel_side"] <= 1024:
        raise ValueError("pixel_side must be an integer from 0 to 1024")
    height = p["height_m"]
    if type(height) not in (float, int) or not math.isfinite(height) or height <= 0:
        raise ValueError("height_m must be positive and finite")
    for key in ("max_triangles", "max_texture_side"):
        if type(p[key]) is not int or p[key] < 1:
            raise ValueError(f"{key} must be a positive integer")
    if type(p["nearest"]) is not bool or not isinstance(p["palette"], list):
        raise ValueError("expected boolean nearest and a palette array")
    if any(not isinstance(c, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in p["palette"]):
        raise ValueError("palette entries must be #RRGGBB")
    if p["pixel_side"] > p["max_texture_side"]:
        raise ValueError("pixel_side exceeds texture budget")
    return p
