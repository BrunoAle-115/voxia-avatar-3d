"""Generate high-resolution PBR textures for VoxIA avatar (PIL + NumPy)."""
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

TEX_DIR = Path("assets/textures")
TEX_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    # 1. Face/skin texture with warm peach tone, blush, delicate freckles, natural rose lips
    w, h = 1024, 1024
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / (w - 1)   # 0..1 left-to-right (0.5 = center front)
    v = yy / (h - 1)   # 0..1 top-to-bottom (0 = crown, 1 = chin)

    # Warm peach-neutral cinematic skin (#E9B59E) matching VoxIA kit palette
    r = np.full((h, w), 234.0, dtype=np.float32)
    g = np.full((h, w), 182.0, dtype=np.float32)
    b = np.full((h, w), 160.0, dtype=np.float32)

    rng = np.random.default_rng(42)
    noise = rng.normal(0.0, 1.4, (h, w)).astype(np.float32)
    r += noise; g += noise * 0.85; b += noise * 0.8

    # Soft peach-rose cheek blush
    for cx in (0.37, 0.63):
        d2 = ((u - cx) / 0.088) ** 2 + ((v - 0.565) / 0.072) ** 2
        blush = np.exp(-d2 * 1.55)
        r += blush * 15.0
        g -= blush * 18.0
        b -= blush * 14.0

    # Subtle warm nose bridge & tip glow
    d_nose = ((u - 0.50) / 0.038) ** 2 + ((v - 0.565) / 0.052) ** 2
    nt = np.exp(-d_nose * 1.8)
    r += nt * 10.0; g -= nt * 12.0; b -= nt * 10.0

    # Soft warm brown eyeshadow shading along upper eye crease
    for ex in (0.375, 0.625):
        d_lid = ((u - ex) / 0.065) ** 2 + ((v - 0.440) / 0.032) ** 2
        sh = np.exp(-d_lid * 1.8)
        r -= sh * 22.0; g -= sh * 28.0; b -= sh * 24.0

    # Subtle jaw/neck AO gradient
    jaw_shade = np.clip((v - 0.82) / 0.16, 0.0, 1.0)
    r -= jaw_shade * 16.0; g -= jaw_shade * 18.0; b -= jaw_shade * 14.0

    # Soft rose-coral sculpted lips with gentle cupid's bow
    # Aligned precisely to MOUTH_Z = 1.448 (lz = -0.057 -> v = 0.5 + 0.057/0.228*0.92 = 0.730)
    lv = 0.730
    cupid_curve = -0.004 * np.exp(-(((u - 0.50) / 0.018) ** 2)) + 0.006 * np.exp(-(((abs(u - 0.50) - 0.030) / 0.020) ** 2))
    # Subtle warm smile turn-up at outer corners
    corner_lift = -0.012 * np.clip((abs(u - 0.50) - 0.035) / 0.065, 0.0, 1.0) ** 1.6
    v_line = lv + corner_lift

    lip_u_env = np.exp(-(((u - 0.50) / 0.088) ** 4))
    lip_upper = np.exp(-(((v - (v_line - 0.013 + cupid_curve)) / 0.014) ** 2)) * lip_u_env
    lip_lower = np.exp(-(((v - (v_line + 0.016)) / 0.019) ** 2)) * np.exp(-(((u - 0.50) / 0.080) ** 4))
    lip = np.clip(np.maximum(lip_upper * 0.92, lip_lower), 0.0, 1.0)
    r = r * (1 - lip) + 204.0 * lip
    g = g * (1 - lip) + 98.0 * lip
    b = b * (1 - lip) + 96.0 * lip

    # Crisp dark rose lip parting line (gentle closed smile at rest)
    seam = np.exp(-(((v - v_line) / 0.0038) ** 2)) * np.exp(-(((u - 0.50) / 0.084) ** 4))
    r -= seam * 85.0; g -= seam * 68.0; b -= seam * 64.0

    # Soft gloss highlight center of lower lip
    gloss = np.exp(-(((u - 0.50) / 0.032) ** 2 + ((v - (v_line + 0.018)) / 0.006) ** 2))
    r += gloss * 28.0; g += gloss * 22.0; b += gloss * 22.0

    arr = np.stack([np.clip(r, 0, 255), np.clip(g, 0, 255), np.clip(b, 0, 255)], axis=-1).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for _ in range(115):
        fx = float(rng.normal(0.50, 0.072))
        fy = float(rng.normal(0.568, 0.022))
        if not (0.31 < fx < 0.69 and 0.515 < fy < 0.618):
            continue
        rad = float(rng.uniform(1.4, 3.0))
        alpha = int(rng.integers(36, 78))
        px, py = fx * w, fy * h
        od.ellipse((px - rad, py - rad, px + rad, py + rad), fill=(132, 78, 56, alpha))
    overlay = overlay.filter(ImageFilter.GaussianBlur(0.75))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    img.save(TEX_DIR / "skin_face.png")

    # 2. Warm honey-chestnut brown iris texture (512x512)
    iw = 512
    iy, ix = np.mgrid[0:iw, 0:iw].astype(np.float32)
    dx = (ix - iw / 2) / (iw / 2)
    dy = (iy - iw / 2) / (iw / 2)
    rad = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)

    ir = np.full((iw, iw), 248.0, dtype=np.float32)
    ig = np.full((iw, iw), 245.0, dtype=np.float32)
    ib = np.full((iw, iw), 242.0, dtype=np.float32)

    sclera_ao = np.clip((rad - 0.58) / 0.40, 0.0, 1.0)
    ir -= sclera_ao * 26.0; ig -= sclera_ao * 30.0; ib -= sclera_ao * 22.0

    # Slightly larger expressive Disney/Pixar iris ratio!
    iris_r = 0.56
    in_iris = rad < iris_r
    t = np.clip(rad / iris_r, 0.0, 1.0)
    fibers = 0.5 + 0.5 * np.sin(ang * 44.0 + np.sin(ang * 13.0) * 1.6)
    fibers2 = 0.5 + 0.5 * np.cos(ang * 73.0 - t * 6.0)
    fmix = fibers * 0.6 + fibers2 * 0.4

    c_r = 152.0 * (1 - t) + 64.0 * t + (fmix - 0.5) * 44.0 * (1 - t * 0.55)
    c_g = 90.0 * (1 - t) + 34.0 * t + (fmix - 0.5) * 26.0 * (1 - t * 0.55)
    c_b = 44.0 * (1 - t) + 19.0 * t + (fmix - 0.5) * 14.0 * (1 - t * 0.55)

    limbal = np.clip((t - 0.78) / 0.22, 0.0, 1.0)
    c_r = c_r * (1 - limbal) + 16.0 * limbal
    c_g = c_g * (1 - limbal) + 10.0 * limbal
    c_b = c_b * (1 - limbal) + 8.0 * limbal

    ir = np.where(in_iris, c_r, ir)
    ig = np.where(in_iris, c_g, ig)
    ib = np.where(in_iris, c_b, ib)

    in_pupil = rad < (iris_r * 0.46)
    ir = np.where(in_pupil, 9.0, ir)
    ig = np.where(in_pupil, 7.0, ig)
    ib = np.where(in_pupil, 11.0, ib)

    catch1 = np.exp(-(((dx + 0.17) / 0.075) ** 2 + ((dy + 0.16) / 0.075) ** 2))
    catch2 = np.exp(-(((dx - 0.18) / 0.036) ** 2 + ((dy - 0.13) / 0.036) ** 2))
    catch = np.clip(catch1 * 0.94 + catch2 * 0.56, 0.0, 1.0)
    ir = ir * (1 - catch) + 255.0 * catch
    ig = ig * (1 - catch) + 253.0 * catch
    ib = ib * (1 - catch) + 255.0 * catch

    iris_arr = np.stack([np.clip(ir, 0, 255), np.clip(ig, 0, 255), np.clip(ib, 0, 255)], axis=-1).astype(np.uint8)
    Image.fromarray(iris_arr, mode="RGB").save(TEX_DIR / "iris_brown.png")

    # 3. Silky dark chestnut hair texture (subtle VERTICAL fine strands, no chunky stripes!)
    hw = 512
    hy, hx = np.mgrid[0:hw, 0:hw].astype(np.float32)
    strands = (
        0.5
        + 0.22 * np.sin(hx * 0.95 + np.sin(hy * 0.015) * 1.4)
        + 0.14 * np.sin(hx * 2.3 + hy * 0.008)
        + 0.08 * np.cos(hx * 5.2)
    )
    # Soft silky sheen gradient from crown darker -> mid warmer chestnut -> tips darker
    v_grad = 0.85 + 0.25 * np.sin((hy / hw) * np.pi)
    hr = (42.0 + strands * 24.0) * v_grad
    hg = (25.0 + strands * 15.0) * v_grad
    hb = (21.0 + strands * 12.0) * v_grad
    hair_arr = np.stack([np.clip(hr, 0, 255), np.clip(hg, 0, 255), np.clip(hb, 0, 255)], axis=-1).astype(np.uint8)
    Image.fromarray(hair_arr, mode="RGB").save(TEX_DIR / "hair_chestnut.png")

    # 4. Woven navy corporate blazer twill
    sw = 256
    sy, sx = np.mgrid[0:sw, 0:sw].astype(np.float32)
    twill = 0.5 + 0.5 * np.sin((sx + sy) * 1.55) * 0.5 + 0.25 * np.sin((sx - sy) * 1.55)
    sr_c = 22.0 + twill * 7.0
    sg_c = 28.0 + twill * 9.0
    sb_c = 50.0 + twill * 14.0
    suit_arr = np.stack([np.clip(sr_c, 0, 255), np.clip(sg_c, 0, 255), np.clip(sb_c, 0, 255)], axis=-1).astype(np.uint8)
    Image.fromarray(suit_arr, mode="RGB").save(TEX_DIR / "suit_navy.png")

    # 5. VoxIA glowing waveform pin logo (256x256 RGBA)
    logo = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    ld = ImageDraw.Draw(logo)
    bars = [
        (46, 108, 66, 148),
        (78, 82, 98, 174),
        (110, 48, 134, 208),
        (146, 74, 168, 182),
        (180, 100, 200, 156),
    ]
    for i, (x0, y0, x1, y1) in enumerate(bars):
        col = (38, 139, 255, 255) if i % 2 == 0 else (56, 201, 244, 255)
        ld.rounded_rectangle((x0, y0, x1, y1), radius=10, fill=col)
    logo.save(TEX_DIR / "voxia_pin.png")
    print("[textures] Regenerated refined PBR textures in", TEX_DIR)


if __name__ == "__main__":
    main()
