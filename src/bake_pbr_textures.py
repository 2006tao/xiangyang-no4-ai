"""Generate seamless glTF-ready 1K/2K PBR image textures (assets/pbr_baked/) and
bleed-free 1024x1024 botanical leaf cluster RGBA sprites (assets/foliage/).

Why: Blender procedural shaders (TexBrick/TexNoise/Mix) silently turn into flat white
plastic when exported to glTF/WebGL! Wiring real image textures + world-scale UVs makes
BOTH Blender Cycles AND real-time Three.js WebGL look photorealistic.
"""
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
from production import input_dir, job, check_textures
HQ_DIR = input_dir("pbr_hq")
OUT_DIR = ROOT / "assets" / "pbr_baked"
FOL_DIR = ROOT / "assets" / "foliage"
SIGNS_DIR = ROOT / "assets" / "signs"

FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"


def _tile_noise(sz, freqs, seed=1):
    """Seamless periodic 2D fBm noise in [0, 1] using FFT-clean sinusoidal harmonics."""
    rng = np.random.default_rng(seed)
    y = np.linspace(0, 2 * math.pi, sz, endpoint=False)[:, None]
    x = np.linspace(0, 2 * math.pi, sz, endpoint=False)[None, :]
    acc = np.zeros((sz, sz), dtype=np.float32)
    wsum = 0.0
    for f, w in freqs:
        for _ in range(4):
            kx = int(rng.integers(-f, f + 1))
            ky = int(rng.integers(-f, f + 1))
            if kx == 0 and ky == 0:
                kx = f
            ph = float(rng.uniform(0, 2 * math.pi))
            acc += w * np.sin(kx * x + ky * y + ph)
            wsum += w
    acc = (acc / max(wsum, 1e-6)) * 0.5 + 0.5
    # Add fine pixel grain
    grain = rng.normal(0.0, 0.04, (sz, sz)).astype(np.float32)
    return np.clip(acc + grain, 0.0, 1.0)


def _height_to_normal(h, strength=2.2):
    """Convert periodic heightfield [0..1] to OpenGL tangent-space normal RGB uint8."""
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * strength
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * strength
    nx = -dx
    ny = dy
    nz = np.ones_like(h)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([(nx * inv_l) * 0.5 + 0.5, (ny * inv_l) * 0.5 + 0.5, (nz * inv_l) * 0.5 + 0.5], axis=-1)
    return (np.clip(rgb, 0.0, 1.0) * 255.0).astype(np.uint8)


def _save_jpg(arr_u8, path, quality=90):
    Image.fromarray(arr_u8).save(path, format="JPEG", quality=quality, subsampling=0)


def _make_ashlar_set(prefix, base_rgb, mortar_rgb, cols, rows, mortar_px, jitter=0.045, rough_range=(0.56, 0.78), seed=10, sz=1024):
    """Seamless orthogonal modular granite / dry-hung ashlar stone PBR set."""
    rng = np.random.default_rng(seed)
    n_macro = _tile_noise(sz, [(2, 1.0), (5, 0.6), (11, 0.35)], seed=seed)
    n_micro = _tile_noise(sz, [(18, 0.8), (37, 0.5), (64, 0.3)], seed=seed + 77)
    speck = rng.normal(0.0, 0.025, (sz, sz)).astype(np.float32)

    img = np.zeros((sz, sz, 3), dtype=np.float32)
    rough = np.zeros((sz, sz), dtype=np.float32)
    height = np.ones((sz, sz), dtype=np.float32)

    cw = sz // cols
    rh = sz // rows
    for r in range(rows):
        y0, y1 = r * rh, (r + 1) * rh if r < rows - 1 else sz
        offset_x = (cw // 2) if (r % 2 == 1 and cols >= 4) else 0
        for c in range(cols):
            val_j = float(rng.uniform(-jitter, jitter))
            warm_j = float(rng.uniform(-0.012, 0.012))
            r_j = float(rng.uniform(rough_range[0], rough_range[1]))
            col_c = np.array([
                base_rgb[0] + val_j + warm_j,
                base_rgb[1] + val_j,
                base_rgb[2] + val_j - warm_j * 0.6,
            ], dtype=np.float32)
            # Fill wrapped horizontal spans
            for cx in range(c * cw + offset_x, (c + 1) * cw + offset_x):
                wx = cx % sz
                img[y0:y1, wx, :] = col_c
                rough[y0:y1, wx] = r_j

    # Add granite crystal grain & subtle weathering
    grain_mod = (n_macro - 0.5) * 0.075 + (n_micro - 0.5) * 0.055 + speck
    img = np.clip(img + grain_mod[:, :, None], 0.02, 0.96)
    rough = np.clip(rough + (n_micro - 0.5) * 0.14, 0.25, 0.96)
    height = np.clip(0.86 + (n_micro - 0.5) * 0.12 + speck * 0.6, 0.0, 1.0)

    # Cut recessed mortar joints cleanly
    mortar_mask = np.zeros((sz, sz), dtype=np.float32)
    for r in range(rows):
        y = r * rh
        for dy in range(-mortar_px // 2, mortar_px - mortar_px // 2):
            mortar_mask[(y + dy) % sz, :] = 1.0
        y0, y1 = r * rh, (r + 1) * rh if r < rows - 1 else sz
        offset_x = (cw // 2) if (r % 2 == 1 and cols >= 4) else 0
        for c in range(cols):
            x = (c * cw + offset_x) % sz
            for dx in range(-mortar_px // 2, mortar_px - mortar_px // 2):
                mortar_mask[y0:y1, (x + dx) % sz] = 1.0

    # Soft chamfer bevel around seams
    m_pil = Image.fromarray((mortar_mask * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=1.1))
    m_soft = np.asarray(m_pil, dtype=np.float32) / 255.0

    m_col = np.array(mortar_rgb, dtype=np.float32)[None, None, :]
    img = img * (1.0 - m_soft[:, :, None]) + m_col * m_soft[:, :, None]
    rough = rough * (1.0 - m_soft) + 0.92 * m_soft
    height = height * (1.0 - m_soft * 0.72)

    _save_jpg((np.clip(img, 0, 1) * 255).astype(np.uint8), OUT_DIR / f"{prefix}_diff.jpg")
    _save_jpg((np.clip(rough, 0, 1) * 255).astype(np.uint8), OUT_DIR / f"{prefix}_rough.jpg")
    _save_jpg(_height_to_normal(height, strength=3.4), OUT_DIR / f"{prefix}_nor.jpg")


def _regrade_hq(src_stem, out_prefix, tint_rgb=(1.0, 1.0, 1.0), gamma=1.0, sat_scale=1.0, target_sz=1024):
    """Resize & color-grade real 2K Poly Haven CC0 maps into fast glTF-ready 1K PBR sets."""
    for kind in ("diff", "rough", "nor"):
        src = HQ_DIR / f"{src_stem}_{kind}.jpg"
        if not src.exists():
            continue
        im = Image.open(src).convert("RGB").resize((target_sz, target_sz), Image.Resampling.LANCZOS)
        arr = np.asarray(im, dtype=np.float32) / 255.0
        if kind == "diff":
            if sat_scale != 1.0:
                lum = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2])[:, :, None]
                arr = lum + (arr - lum) * sat_scale
            arr = np.power(np.clip(arr, 1e-4, 1.0), gamma)
            arr[:, :, 0] *= tint_rgb[0]
            arr[:, :, 1] *= tint_rgb[1]
            arr[:, :, 2] *= tint_rgb[2]
            arr = np.clip(arr, 0.0, 1.0)
        _save_jpg((arr * 255).astype(np.uint8), OUT_DIR / f"{out_prefix}_{kind}.jpg", quality=88)


def _make_snow_and_water(sz=1024):
    # Sparkling winter snowdrifts
    h_snow = _tile_noise(sz, [(2, 1.0), (5, 0.65), (12, 0.35), (28, 0.18)], seed=901)
    snow_rgb = np.stack([
        0.84 + h_snow * 0.10,
        0.87 + h_snow * 0.09,
        0.92 + h_snow * 0.07,
    ], axis=-1)
    snow_rough = np.clip(0.48 + (1.0 - h_snow) * 0.28, 0.35, 0.85)
    _save_jpg((np.clip(snow_rgb, 0, 1) * 255).astype(np.uint8), OUT_DIR / "snow_fresh_diff.jpg")
    _save_jpg((snow_rough * 255).astype(np.uint8), OUT_DIR / "snow_fresh_rough.jpg")
    _save_jpg(_height_to_normal(h_snow, strength=2.6), OUT_DIR / "snow_fresh_nor.jpg")

    # Seamless dual-scale wind-driven water normal map
    h_w = _tile_noise(sz, [(4, 0.9), (9, 0.7), (19, 0.5), (38, 0.35)], seed=512)
    _save_jpg(_height_to_normal(h_w, strength=2.2), OUT_DIR / "water_ripple_nor.jpg")


def _bleed_rgb_into_transparent(rgba_pil, passes=14):
    """Eliminate dark/black alpha-fringe halos in WebGL mipmaps by bleeding leaf RGB outward."""
    arr = np.asarray(rgba_pil, dtype=np.float32)
    rgb = arr[:, :, :3].copy()
    alpha = arr[:, :, 3:4] / 255.0
    mask = (alpha > 0.05).astype(np.float32)
    for _ in range(passes):
        # 4-neighbor dilation of RGB from opaque pixels into transparent pixels
        nb_rgb = (
            np.roll(rgb * mask, 1, axis=0) + np.roll(rgb * mask, -1, axis=0) +
            np.roll(rgb * mask, 1, axis=1) + np.roll(rgb * mask, -1, axis=1)
        )
        nb_w = (
            np.roll(mask, 1, axis=0) + np.roll(mask, -1, axis=0) +
            np.roll(mask, 1, axis=1) + np.roll(mask, -1, axis=1)
        )
        fill = (mask < 0.5) & (nb_w > 0.5)
        rgb = np.where(fill, nb_rgb / np.maximum(nb_w, 1e-6), rgb)
        mask = np.where(fill, 1.0, mask)
    out = np.concatenate([np.clip(rgb, 0, 255), arr[:, :, 3:4]], axis=-1).astype(np.uint8)
    return Image.fromarray(out, mode="RGBA")


def _draw_leaf_poly(draw, cx, cy, length, width, angle, color, vein_col=None, shape="oval"):
    ca, sa = math.cos(angle), math.sin(angle)
    def xf(lx, ly):
        return (cx + lx * ca - ly * sa, cy + lx * sa + ly * ca)

    if shape == "ginkgo":
        # Fan-shaped bilobed ginkgo leaf
        pts = [
            xf(0, 0),
            xf(length * 0.45, -width * 0.25),
            xf(length * 0.92, -width * 0.58),
            xf(length * 1.02, -width * 0.22),
            xf(length * 0.80, 0.0),
            xf(length * 1.02, width * 0.22),
            xf(length * 0.92, width * 0.58),
            xf(length * 0.45, width * 0.25),
        ]
    elif shape == "willow":
        pts = [
            xf(0, 0),
            xf(length * 0.25, -width * 0.42),
            xf(length * 0.65, -width * 0.36),
            xf(length, 0),
            xf(length * 0.65, width * 0.36),
            xf(length * 0.25, width * 0.42),
        ]
    else:
        pts = [
            xf(0, 0),
            xf(length * 0.26, -width * 0.48),
            xf(length * 0.62, -width * 0.44),
            xf(length * 0.88, -width * 0.18),
            xf(length, 0),
            xf(length * 0.88, width * 0.18),
            xf(length * 0.62, width * 0.44),
            xf(length * 0.26, width * 0.48),
        ]
    draw.polygon(pts, fill=color)
    if vein_col:
        draw.line([xf(length * 0.05, 0), xf(length * 0.85, 0)], fill=vein_col, width=2)


def _make_botanical_spray(filename, palette, twig_col, n_twigs=9, leaves_per_twig=26, shape="oval", seed=101, sz=1024):
    """High-density sunlit 1024x1024 botanical branch-and-leaf cluster RGBA with bleed-free edges."""
    rng = random.Random(seed)
    im = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)

    # Central main stem curving gracefully from bottom center
    cx0, cy0 = sz * 0.50, sz * 0.94
    twigs = []
    if shape == "willow":
        # Hanging graceful willow strands from top-center
        for t in range(14):
            sx = sz * (0.14 + 0.72 * (t / 13.0)) + rng.uniform(-18, 18)
            sy = sz * rng.uniform(0.04, 0.14)
            ex = sx + rng.uniform(-45, 45)
            ey = sz * rng.uniform(0.82, 0.96)
            draw.line([(sx, sy), ((sx + ex) * 0.5 + rng.uniform(-16, 16), (sy + ey) * 0.5), (ex, ey)], fill=twig_col, width=4)
            twigs.append((sx, sy, ex, ey))
    else:
        top_x, top_y = sz * 0.50 + rng.uniform(-22, 22), sz * 0.16
        draw.line([(cx0, cy0), (sz * 0.50, sz * 0.55), (top_x, top_y)], fill=twig_col, width=10)
        for t in range(n_twigs):
            frac = 0.16 + 0.74 * (t / max(1, n_twigs - 1))
            sx = cx0 + (top_x - cx0) * frac
            sy = cy0 + (top_y - cy0) * frac
            side = -1 if t % 2 == 0 else 1
            ang = -math.pi * 0.5 + side * rng.uniform(0.32, 1.08)
            tl = sz * rng.uniform(0.24, 0.40) * (1.05 - 0.35 * abs(frac - 0.52))
            ex = sx + math.cos(ang) * tl
            ey = sy + math.sin(ang) * tl
            draw.line([(sx, sy), (ex, ey)], fill=twig_col, width=6)
            twigs.append((sx, sy, ex, ey))
        twigs.append((cx0, cy0 * 0.85, top_x, top_y))

    # Populate dense sunlit overlapping leaves along every twig
    for sx, sy, ex, ey in twigs:
        tang = math.atan2(ey - sy, ex - sx)
        for k in range(leaves_per_twig):
            u = rng.uniform(0.08, 1.02)
            lx = sx + (ex - sx) * u + rng.uniform(-28, 28)
            ly = sy + (ey - sy) * u + rng.uniform(-28, 28)
            side = -1 if k % 2 == 0 else 1
            if shape == "willow":
                lang = math.pi * 0.5 + side * rng.uniform(0.12, 0.42)
                llen = rng.uniform(72, 122)
                lwid = rng.uniform(14, 24)
            elif shape == "ginkgo":
                lang = tang + side * rng.uniform(0.35, 1.25)
                llen = rng.uniform(54, 88)
                lwid = rng.uniform(62, 98)
            else:
                lang = tang + side * rng.uniform(0.28, 1.15)
                llen = rng.uniform(58, 102)
                lwid = rng.uniform(30, 52)
            base_c = rng.choice(palette)
            # Subtle warm sunlit highlight on upper leaves
            sun_boost = int((1.0 - ly / sz) * 20)
            col = (
                min(255, max(0, base_c[0] + sun_boost + rng.randint(-8, 10))),
                min(255, max(0, base_c[1] + sun_boost + rng.randint(-8, 10))),
                min(255, max(0, base_c[2] + int(sun_boost * 0.5) + rng.randint(-6, 8))),
                255,
            )
            vcol = (min(255, col[0] + 24), min(255, col[1] + 28), min(255, col[2] + 14), 255)
            _draw_leaf_poly(draw, lx, ly, llen, lwid, lang, col, vein_col=vcol, shape=shape)

    im = _bleed_rgb_into_transparent(im, passes=16)
    im.save(FOL_DIR / filename, format="PNG", optimize=True)


def _make_canteen_menu_banner():
    w, h = 2048, 320
    im = Image.new("RGB", (w, h), (38, 28, 24))
    draw = ImageDraw.Draw(im)
    try:
        f_title = ImageFont.truetype(FONT_BOLD, 64)
        f_sub = ImageFont.truetype(FONT_BOLD, 30)
    except Exception:
        f_title = ImageFont.load_default()
        f_sub = ImageFont.load_default()

    stalls = [
        ("襄阳牛肉面", "牛杂面 · 豆腐面 · 豆腐脑", (172, 46, 36)),
        ("自选营养快餐", "两荤两素 · 现炒热菜", (184, 112, 32)),
        ("瓦罐煨汤", "排骨藕汤 · 菌菇鸡汤", (142, 76, 36)),
        ("特色小炒盖饭", "鱼香肉丝 · 青椒肉丝", (42, 108, 72)),
        ("风味面点早点", "小笼包 · 烧麦 · 豆浆", (52, 86, 134)),
    ]
    sw = w // len(stalls)
    for i, (t, sub, bg) in enumerate(stalls):
        x0, x1 = i * sw + 10, (i + 1) * sw - 10
        draw.rounded_rectangle([x0, 18, x1, h - 18], radius=16, fill=bg, outline=(242, 212, 148), width=4)
        draw.text((x0 + 28, 62), t, fill=(255, 248, 224), font=f_title)
        draw.text((x0 + 28, 182), sub, fill=(246, 226, 182), font=f_sub)
    im.save(SIGNS_DIR / "canteen_menu_strip.png", format="PNG")


def main():
    print("[BakePBR] Baking modular ashlar stone, plaza granite & dry-hung wall 1K PBR sets...", flush=True)
    # 1. Modular sunlit Zhishan granite plaza pavers
    _make_ashlar_set("plaza_granite", (0.64, 0.63, 0.60), (0.34, 0.34, 0.33), cols=4, rows=4, mortar_px=5, jitter=0.045, rough_range=(0.54, 0.74), seed=11)
    # 2. Dark flamed charcoal granite accents/curbs
    _make_ashlar_set("dark_granite", (0.24, 0.25, 0.27), (0.12, 0.13, 0.14), cols=4, rows=4, mortar_px=4, jitter=0.032, rough_range=(0.48, 0.68), seed=22)
    # 3. Warm grey sidewalk granite
    _make_ashlar_set("sidewalk_granite", (0.56, 0.55, 0.52), (0.30, 0.30, 0.29), cols=4, rows=8, mortar_px=4, jitter=0.040, rough_range=(0.60, 0.78), seed=33)
    # 4. Dry-hung cream beige Xiangyang stone wall cladding (1.2m x 0.6m panels)
    _make_ashlar_set("dryhung_cream", (0.76, 0.72, 0.64), (0.44, 0.41, 0.37), cols=4, rows=8, mortar_px=4, jitter=0.032, rough_range=(0.60, 0.74), seed=44)
    # 5. Clean light-grey canteen & interior tile
    _make_ashlar_set("canteen_tile", (0.74, 0.74, 0.71), (0.48, 0.48, 0.46), cols=6, rows=6, mortar_px=3, jitter=0.020, rough_range=(0.24, 0.36), seed=55)

    print("[BakePBR] Color-grading 2K Poly Haven CC0 asphalt, grass, brick & bark into glTF-ready 1K sets...", flush=True)
    _regrade_hq("asphalt_04", "asphalt_dark", tint_rgb=(0.56, 0.58, 0.62), gamma=1.22, sat_scale=0.65, target_sz=1024)
    _regrade_hq("leafy_grass", "lawn_rich", tint_rgb=(0.76, 0.96, 0.64), gamma=1.12, sat_scale=0.92, target_sz=1024)
    _regrade_hq("red_brick_03", "brick_russet", tint_rgb=(0.94, 0.72, 0.58), gamma=1.12, sat_scale=1.08, target_sz=1024)
    _regrade_hq("bark_brown_02", "bark_camphor", tint_rgb=(0.86, 0.82, 0.76), gamma=1.08, sat_scale=0.88, target_sz=1024)

    _make_snow_and_water(1024)
    _make_canteen_menu_banner()

    print("[BakePBR] Generating bleed-free 1024x1024 botanical leaf cluster sprays...", flush=True)
    _make_botanical_spray(
        "leaf_spray_camphor.png",
        palette=[(46, 98, 42), (58, 118, 48), (74, 134, 54), (38, 84, 36), (86, 142, 62)],
        twig_col=(82, 64, 48, 255), n_twigs=10, leaves_per_twig=30, shape="oval", seed=101,
    )
    _make_botanical_spray(
        "leaf_spray_ginkgo.png",
        palette=[(176, 146, 56), (192, 160, 62), (154, 128, 48), (138, 136, 54), (168, 132, 46)],
        twig_col=(96, 78, 58, 255), n_twigs=10, leaves_per_twig=28, shape="ginkgo", seed=202,
    )
    _make_botanical_spray(
        "leaf_spray_sakura.png",
        palette=[(236, 192, 204), (244, 212, 222), (222, 168, 184), (248, 228, 234), (92, 132, 62)],
        twig_col=(88, 66, 56, 255), n_twigs=10, leaves_per_twig=30, shape="oval", seed=303,
    )
    _make_botanical_spray(
        "leaf_spray_magnolia.png",
        palette=[(56, 108, 46), (68, 124, 54), (48, 94, 40), (236, 232, 220), (244, 240, 230)],
        twig_col=(88, 72, 56, 255), n_twigs=9, leaves_per_twig=26, shape="oval", seed=404,
    )
    _make_botanical_spray(
        "leaf_spray_willow.png",
        palette=[(72, 128, 52), (92, 146, 62), (58, 112, 44), (108, 156, 70)],
        twig_col=(94, 88, 52, 255), n_twigs=14, leaves_per_twig=34, shape="willow", seed=505,
    )
    print(f"[BakePBR] DONE -> {len(list(OUT_DIR.glob('*.jpg')))} baked PBR maps + 5 bleed-free 1K leaf sprays!", flush=True)


if __name__ == "__main__":
    with job('bake') as report:
        for folder in (OUT_DIR, FOL_DIR, SIGNS_DIR):
            if not folder.resolve().is_relative_to(ROOT):
                raise RuntimeError(f'Refuse to bake into a shared source directory: {folder}')
        for stem in ('asphalt_04', 'leafy_grass', 'red_brick_03', 'bark_brown_02'):
            for suffix in ('diff', 'nor', 'rough'):
                with Image.open(HQ_DIR / f"{stem}_{suffix}.jpg") as img:
                    img.verify()
        for folder in (OUT_DIR, FOL_DIR, SIGNS_DIR):
            folder.mkdir(exist_ok=True, parents=True)
        main()
        report['export_inputs'] = len(check_textures(OUT_DIR))
