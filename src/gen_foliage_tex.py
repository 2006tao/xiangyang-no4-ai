"""Generates crisp 1024x1024 RGBA alpha-cutout botanical multi-leaf twig sprays,
3D grass tuft alpha blades, tulip flower clusters, and corridor honor-board signage
for Cycles photorealistic foliage & exterior corridor detail."""
import math
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FOL_DIR = ROOT / "assets" / "foliage"
SIGNS_DIR = ROOT / "assets" / "signs"
FOL_DIR.mkdir(parents=True, exist_ok=True)
SIGNS_DIR.mkdir(parents=True, exist_ok=True)


def _draw_leaf(draw, cx, cy, length, width, angle, fill, vein_col=None):
    ca, sa = math.cos(angle), math.sin(angle)
    # Organic pointed ellipse with 12 control points
    pts = []
    n = 12
    for i in range(n):
        t = 2.0 * math.pi * i / n
        # Taper tip sharper than base
        lx = math.cos(t) * length * 0.5
        ly = math.sin(t) * width * 0.5 * (1.0 - 0.28 * math.cos(t))
        wx = cx + lx * ca - ly * sa
        wy = cy + lx * sa + ly * ca
        pts.append((wx, wy))
    draw.polygon(pts, fill=fill)
    if vein_col:
        p0 = (cx - length * 0.44 * ca, cy - length * 0.44 * sa)
        p1 = (cx + length * 0.44 * ca, cy + length * 0.44 * sa)
        draw.line([p0, p1], fill=vein_col, width=2)


def _draw_ginkgo_leaf(draw, cx, cy, r, angle, fill):
    """Authentic fan-shaped bilobed ginkgo leaf!"""
    pts = [(cx, cy)]
    for i in range(13):
        u = i / 12.0
        a = angle - 0.72 + u * 1.44
        notch = 0.80 if abs(u - 0.5) < 0.09 else 1.0
        rad = r * notch * (0.94 + 0.08 * math.sin(u * math.pi * 5))
        pts.append((cx + math.cos(a) * rad, cy + math.sin(a) * rad))
    draw.polygon(pts, fill=fill)


def _draw_sakura_blossom(draw, cx, cy, r, rng, col_a, col_b):
    base_a = rng.uniform(0, math.pi * 2)
    for k in range(5):
        a = base_a + k * (2.0 * math.pi / 5.0)
        px = cx + math.cos(a) * r * 0.52
        py = cy + math.sin(a) * r * 0.52
        c = col_a if k % 2 == 0 else col_b
        _draw_leaf(draw, px, py, r * 0.92, r * 0.64, a, c)
    draw.ellipse([cx - r * 0.18, cy - r * 0.18, cx + r * 0.18, cy + r * 0.18], fill=(235, 185, 95, 255))


def gen_branch_spray(filename, species, seed):
    rng = random.Random(seed)
    W = 1024
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Central woody stem + 6 side twigs
    stem_col = (72, 54, 38, 255) if species != "sakura" else (68, 46, 44, 255)
    twig_tips = []
    # Main stem from bottom center upward
    draw.line([(W * 0.5, W * 0.96), (W * 0.51, W * 0.55), (W * 0.49, W * 0.14)], fill=stem_col, width=10)
    for k in range(7):
        t = 0.22 + k * 0.105
        sx = W * (0.50 + 0.01 * math.sin(k))
        sy = W * (0.92 - t * 0.78)
        side = -1 if k % 2 == 0 else 1
        ang = -math.pi * 0.5 + side * rng.uniform(0.55, 1.05)
        blen = W * rng.uniform(0.22, 0.36) * (1.15 - 0.45 * abs(t - 0.55))
        ex = sx + math.cos(ang) * blen
        ey = sy + math.sin(ang) * blen
        draw.line([(sx, sy), (ex, ey)], fill=stem_col, width=6)
        twig_tips.append((sx, sy, ex, ey, ang))

    # Populate dense realistic leaves / blossoms along main stem and every side twig!
    if species == "camphor":
        pal = [(42, 86, 34, 255), (56, 108, 40, 255), (72, 126, 48, 255), (34, 72, 28, 255), (86, 138, 54, 255)]
        vein = (104, 152, 64, 255)
        for sx, sy, ex, ey, ang in twig_tips:
            for j in range(11):
                u = 0.12 + j * 0.088
                px = sx + (ex - sx) * u + rng.uniform(-18, 18)
                py = sy + (ey - sy) * u + rng.uniform(-18, 18)
                la = ang + (0.65 if j % 2 == 0 else -0.65) + rng.uniform(-0.3, 0.3)
                _draw_leaf(draw, px, py, rng.uniform(92, 138), rng.uniform(44, 68), la, rng.choice(pal), vein)
        for j in range(28):
            px = W * 0.5 + rng.uniform(-240, 240)
            py = W * rng.uniform(0.10, 0.82)
            _draw_leaf(draw, px, py, rng.uniform(86, 132), rng.uniform(42, 64), rng.uniform(0, math.pi * 2), rng.choice(pal), vein)

    elif species == "ginkgo":
        pal = [(216, 168, 28, 255), (236, 192, 42, 255), (194, 146, 20, 255), (244, 210, 68, 255), (180, 156, 34, 255)]
        for sx, sy, ex, ey, ang in twig_tips:
            for j in range(11):
                u = 0.14 + j * 0.085
                px = sx + (ex - sx) * u + rng.uniform(-22, 22)
                py = sy + (ey - sy) * u + rng.uniform(-22, 22)
                la = ang + rng.uniform(-0.8, 0.8)
                _draw_ginkgo_leaf(draw, px, py, rng.uniform(54, 86), la, rng.choice(pal))
        for j in range(26):
            px = W * 0.5 + rng.uniform(-250, 250)
            py = W * rng.uniform(0.10, 0.84)
            _draw_ginkgo_leaf(draw, px, py, rng.uniform(50, 82), rng.uniform(0, math.pi * 2), rng.choice(pal))

    elif species == "sakura":
        for sx, sy, ex, ey, ang in twig_tips:
            for j in range(8):
                u = 0.18 + j * 0.11
                px = sx + (ex - sx) * u + rng.uniform(-26, 26)
                py = sy + (ey - sy) * u + rng.uniform(-26, 26)
                _draw_sakura_blossom(draw, px, py, rng.uniform(42, 66), rng, (250, 212, 224, 255), (240, 178, 198, 255))
        for j in range(22):
            px = W * 0.5 + rng.uniform(-250, 250)
            py = W * rng.uniform(0.12, 0.80)
            _draw_sakura_blossom(draw, px, py, rng.uniform(38, 62), rng, (255, 228, 236, 255), (236, 168, 192, 255))

    elif species == "magnolia":
        lpal = [(54, 102, 42, 255), (68, 118, 50, 255), (42, 84, 34, 255)]
        for sx, sy, ex, ey, ang in twig_tips:
            for j in range(8):
                u = 0.15 + j * 0.10
                px = sx + (ex - sx) * u + rng.uniform(-20, 20)
                py = sy + (ey - sy) * u + rng.uniform(-20, 20)
                _draw_leaf(draw, px, py, rng.uniform(100, 145), rng.uniform(48, 72), ang + rng.uniform(-0.7, 0.7), rng.choice(lpal))
        for j in range(18):
            px = W * 0.5 + rng.uniform(-240, 240)
            py = W * rng.uniform(0.12, 0.76)
            _draw_sakura_blossom(draw, px, py, rng.uniform(46, 72), rng, (252, 248, 240, 255), (242, 232, 218, 255))

    else:  # willow — long slender cascading leaves hanging downward!
        img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        pal = [(66, 122, 44, 255), (84, 142, 52, 255), (52, 102, 36, 255), (96, 152, 58, 255)]
        for st in range(5):
            sx = W * (0.20 + st * 0.15)
            draw.line([(sx, 20), (sx + rng.uniform(-18, 18), W - 30)], fill=(78, 96, 46, 255), width=4)
            for j in range(22):
                py = 40 + j * 42 + rng.uniform(-8, 8)
                side = -1 if j % 2 == 0 else 1
                px = sx + side * rng.uniform(18, 42)
                la = math.pi * 0.5 + side * rng.uniform(0.25, 0.55)
                _draw_leaf(draw, px, py, rng.uniform(95, 138), rng.uniform(16, 24), la, rng.choice(pal))

    out = FOL_DIR / filename
    img.save(out)
    print(f"Generated {out.name}", flush=True)


def gen_grass_tuft():
    rng = random.Random(77)
    W = 512
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pal = [(48, 96, 30, 255), (66, 118, 38, 255), (84, 134, 44, 255), (38, 78, 24, 255), (102, 146, 52, 255)]
    for i in range(65):
        bx = rng.uniform(W * 0.08, W * 0.92)
        h = rng.uniform(W * 0.42, W * 0.92)
        lean = rng.uniform(-85, 85)
        bw = rng.uniform(7, 14)
        col = rng.choice(pal)
        pts = [
            (bx - bw * 0.5, W),
            (bx + lean * 0.45 - bw * 0.25, W - h * 0.55),
            (bx + lean, W - h),
            (bx + lean * 0.45 + bw * 0.25, W - h * 0.55),
            (bx + bw * 0.5, W),
        ]
        draw.polygon(pts, fill=col)
    out = FOL_DIR / "grass_tuft_alpha.png"
    img.save(out)
    print(f"Generated {out.name}", flush=True)


def gen_corridor_honor_board():
    """Authentic Xiangyang No.4 red-and-black corridor class honor / celebrity board (step_93.png)."""
    W, H = 512, 768
    img = Image.new("RGB", (W, H), (28, 30, 34))
    d = ImageDraw.Draw(img)
    d.rectangle([10, 10, W - 10, H - 10], outline=(165, 34, 28), width=12)
    d.rectangle([28, 28, W - 28, 128], fill=(158, 28, 24))
    d.rectangle([42, 152, W - 42, 560], fill=(236, 232, 224))
    d.rectangle([62, 178, W - 62, 430], fill=(190, 198, 206))
    d.rectangle([42, 584, W - 42, 720], fill=(158, 28, 24))
    try:
        f_title = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 44)
        f_sub = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 30)
    except Exception:
        f_title = f_sub = ImageFont.load_default()
    d.text((W // 2, 78), "杰出校友 · 状元榜", fill=(252, 214, 118), font=f_title, anchor="mm")
    d.text((W // 2, 495), "博学笃志 · 追求卓越", fill=(42, 44, 48), font=f_sub, anchor="mm")
    d.text((W // 2, 652), "湖北省襄阳市第四中学", fill=(252, 226, 152), font=f_sub, anchor="mm")
    out = SIGNS_DIR / "corridor_honor_board.png"
    img.save(out)
    print(f"Generated {out.name}", flush=True)


def gen_mingde_crimson_sign():
    """Crisp transparent-style grey granite lintel with raised crimson '明 德 楼' matching step_74.png."""
    for fname, txt in (("plaque_mingde_red.png", "明  德  楼"), ("plaque_lide_red.png", "立  德  楼"),
                       ("plaque_houde_red.png", "厚  德  楼"), ("plaque_zhishan_red.png", "至  善  楼")):
        W, H = 1600, 360
        img = Image.new("RGB", (W, H), (186, 189, 192))
        d = ImageDraw.Draw(img)
        # Subtle dry-hung grey granite stone joint grid lines matching step_74.png!
        for x in range(0, W, 160):
            d.line([(x, 0), (x, H)], fill=(142, 146, 150), width=3)
        for y in range(0, H, 120):
            d.line([(0, y), (W, y)], fill=(142, 146, 150), width=3)
        try:
            font = ImageFont.truetype("/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc", 168)
        except Exception:
            font = ImageFont.load_default()
        # Soft drop shadow + rich crimson raised calligraphy
        d.text((W // 2 + 6, H // 2 + 8), txt, fill=(85, 22, 20), font=font, anchor="mm")
        d.text((W // 2, H // 2), txt, fill=(166, 26, 28), font=font, anchor="mm")
        out = SIGNS_DIR / fname
        img.save(out)
        print(f"Generated {out.name}", flush=True)


if __name__ == "__main__":
    gen_branch_spray("leaf_spray_camphor.png", "camphor", 101)
    gen_branch_spray("leaf_spray_ginkgo.png", "ginkgo", 202)
    gen_branch_spray("leaf_spray_sakura.png", "sakura", 303)
    gen_branch_spray("leaf_spray_magnolia.png", "magnolia", 404)
    gen_branch_spray("leaf_spray_willow.png", "willow", 505)
    gen_grass_tuft()
    gen_corridor_honor_board()
    gen_mingde_crimson_sign()
