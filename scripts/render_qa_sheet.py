"""Render multi-angle & lip-sync QA views of assets/blender/VoxIA_Avatar.blend."""
from __future__ import annotations

import math
from pathlib import Path
import bpy
from mathutils import Vector

OUT_DIR = Path(__file__).resolve().parent.parent / "assets" / "blender" / "renders"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def set_cam(loc, target, lens=55.0):
    cam = bpy.context.scene.camera
    cam.location = Vector(loc)
    cam.data.lens = lens
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def reset_shapes():
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.data.shape_keys:
            for kb in obj.data.shape_keys.key_blocks:
                if kb.name != "Basis":
                    kb.value = 0.0


def set_shapes(weights: dict[str, float]):
    reset_shapes()
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.data.shape_keys:
            kbs = obj.data.shape_keys.key_blocks
            for k, v in weights.items():
                if k in kbs:
                    kbs[k].value = v


def render(name: str, res_x=640, res_y=640):
    scene = bpy.context.scene
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.image_settings.file_format = "PNG"
    scene.eevee.taa_render_samples = 16 if hasattr(scene.eevee, "taa_render_samples") else 16
    out = OUT_DIR / f"{name}.png"
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    print(f"[qa] Rendered {out}")


def main():
    reset_shapes()
    # 1. Portrait close-up
    set_cam((0.0, -0.78, 1.49), (0.0, 0.0, 1.46), lens=62)
    render("01_portrait_neutral")

    # 2. 3/4 bust view (matching reference board angle!)
    set_cam((0.46, -0.82, 1.48), (0.0, 0.0, 1.41), lens=54)
    render("02_three_quarter")

    # 3. Side profile (headset side -X)
    set_cam((-0.88, -0.10, 1.49), (0.0, 0.0, 1.47), lens=60)
    render("03_profile_headset")

    # 4. Full body front
    set_cam((0.0, -3.10, 0.92), (0.0, 0.0, 0.86), lens=44)
    render("04_full_body", 540, 820)

    # 5. Mouth A wide open
    set_cam((0.0, -0.58, 1.47), (0.0, -0.04, 1.45), lens=68)
    set_shapes({"jawOpen": 0.85, "mouthUpperUpLeft": 0.12, "mouthUpperUpRight": 0.12})
    render("05_viseme_A")

    # 6. Mouth O rounded
    set_shapes({"jawOpen": 0.45, "mouthFunnel": 0.85})
    render("06_viseme_O")

    # 7. Warm smile + subtle blink
    set_cam((0.0, -0.78, 1.49), (0.0, 0.0, 1.46), lens=62)
    set_shapes({
        "mouthSmileLeft": 0.65, "mouthSmileRight": 0.65,
        "cheekSquintLeft": 0.28, "cheekSquintRight": 0.28,
        "eyeBlinkLeft": 0.0, "eyeBlinkRight": 0.0,
        "browOuterUpLeft": 0.2, "browOuterUpRight": 0.2,
    })
    render("07_warm_smile")

    # 8. Blink closed test
    set_shapes({"eyeBlinkLeft": 1.0, "eyeBlinkRight": 1.0, "mouthSmileLeft": 0.25, "mouthSmileRight": 0.25})
    render("08_blink_closed")

    reset_shapes()


if __name__ == "__main__":
    main()
