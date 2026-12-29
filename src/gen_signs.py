#!/usr/bin/env python3
"""Generate crisp 2K architectural signage, cloth banners, book calligraphy, and road signs via Pillow."""
import json
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "signs"
OUT.mkdir(parents=True, exist_ok=True)

FONT_SERIF = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
FONT_SANS = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_BLACK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc"


def load_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


def save_banner(fname, text, w=2048, h=220):
    img = Image.new("RGB", (w, h), (176, 24, 24))
    draw = ImageDraw.Draw(img)
    # Subtle cloth vertical folds
    for x in range(0, w, 56):
        draw.rectangle([x, 0, x + 22, h], fill=(186, 30, 30))
        draw.rectangle([x + 28, 0, x + 42, h], fill=(160, 20, 20))
    draw.rectangle([14, 14, w - 14, h - 14], outline=(242, 198, 52), width=6)
    font = load_font(FONT_BLACK, 84)
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((w - tw) / 2, (h - th) / 2 - 8), text, font=font, fill=(252, 224, 72))
    img.save(OUT / fname)


def save_plaque(fname, title, sub="", bg=(138, 34, 28), fg=(245, 212, 128), border=(212, 174, 96),
                font_path=FONT_SERIF, w=2048, h=420, title_size=148, sub_size=52):
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    if border:
        draw.rectangle([16, 16, w - 16, h - 16], outline=border, width=10)
    f1 = load_font(font_path, title_size)
    b1 = draw.textbbox((0, 0), title, font=f1)
    tw, th = b1[2] - b1[0], b1[3] - b1[1]
    ty = (h - th) / 2 - (42 if sub else 10)
    # Subtle embossed shadow
    draw.text(((w - tw) / 2 + 4, ty + 4), title, font=f1, fill=(30, 12, 10))
    draw.text(((w - tw) / 2, ty), title, font=f1, fill=fg)
    if sub:
        f2 = load_font(FONT_SANS, sub_size)
        b2 = draw.textbbox((0, 0), sub, font=f2)
        sw = b2[2] - b2[0]
        draw.text(((w - sw) / 2, ty + th + 32), sub, font=f2, fill=fg)
    img.save(OUT / fname)


def save_open_book_pages():
    # Real Xiangyang No.4 South Gate open stone book: left "追求卓越", right "崇尚科学" (vertical calligraphy!)
    w, h = 2048, 1280
    img = Image.new("RGB", (w, h), (222, 218, 208))
    draw = ImageDraw.Draw(img)
    # Center spine shading
    for dx in range(-45, 46):
        shade = int(222 - (1 - abs(dx) / 46.0) * 58)
        draw.line([(w // 2 + dx, 0), (w // 2 + dx, h)], fill=(shade, shade - 3, shade - 6))
    # Fine thin red engraved page border frames + subtle ruled vertical calligraphy guide lines (1:1 to `step_16_shot_2.png`!)
    for x0, x1 in [(70, w // 2 - 70), (w // 2 + 70, w - 70)]:
        draw.rectangle([x0, 70, x1, h - 70], outline=(168, 46, 38), width=10)
        draw.rectangle([x0 + 22, 92, x1 - 22, h - 92], outline=(168, 46, 38), width=4)
        # Subtle ruled vertical page column lines matching real carved marble book
        for rx in range(x0 + 170, x1 - 120, 210):
            draw.line([(rx, 96), (rx, h - 96)], fill=(192, 188, 180), width=3)

    font = load_font(FONT_SERIF, 225)
    ink = (36, 36, 40)  # Crisp charcoal-black carved calligraphy ink (`step_16_shot_2.png`!)
    # Traditional vertical right-to-left columns:
    # Left page: right col 追/求, left col 卓/越
    left_cols = [("卓", "越"), ("追", "求")]
    for ci, col in enumerate(left_cols):
        cx = 285 + ci * 340
        for ri, ch in enumerate(col):
            cy = 235 + ri * 405
            draw.text((cx, cy), ch, font=font, fill=ink)
    # Right page: right col 崇/尚, left col 科/學
    right_cols = [("科", "學"), ("崇", "尚")]
    for ci, col in enumerate(right_cols):
        cx = w // 2 + 215 + ci * 340
        for ri, ch in enumerate(col):
            cy = 235 + ri * 405
            draw.text((cx, cy), ch, font=font, fill=ink)
    img.save(OUT / "open_book_pages.png")


def save_street_sign(fname, cn, en):
    w, h = 1024, 340
    img = Image.new("RGB", (w, h), (21, 78, 146))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 236, w, h], fill=(244, 246, 248))
    draw.rectangle([12, 12, w - 12, h - 12], outline=(244, 246, 248), width=10)
    f1 = load_font(FONT_BLACK, 118)
    b1 = draw.textbbox((0, 0), cn, font=f1)
    draw.text(((w - (b1[2] - b1[0])) / 2, 48), cn, font=f1, fill=(250, 252, 255))
    f2 = load_font(FONT_SANS, 48)
    b2 = draw.textbbox((0, 0), en, font=f2)
    draw.text(((w - (b2[2] - b2[0])) / 2, 258), en, font=f2, fill=(21, 78, 146))
    img.save(OUT / fname)


def save_pergola_wood():
    # Warm inscribed wooden plank texture for 劝学长廊 (matching step_61_shot_3.png!)
    w, h = 512, 2048
    img = Image.new("RGB", (w, h), (138, 84, 38))
    draw = ImageDraw.Draw(img)
    for x in range(0, w, 8):
        tone = 132 + ((x * 17) % 24) - 12
        draw.line([(x, 0), (x, h)], fill=(tone, int(tone * 0.61), int(tone * 0.28)), width=6)
    font = load_font(FONT_SERIF, 136)
    quote = "学而不思则罔思而不学则殆"
    for i, ch in enumerate(quote):
        cy = 80 + i * 156
        draw.text((190, cy), ch, font=font, fill=(58, 28, 12))
    img.save(OUT / "pergola_wood_inscribed.png")


def save_gym_scoreboard():
    """Generate crisp 2K SMD LED arena scoreboard for 襄阳四中体育馆 2F Indoor Basketball Arena."""
    w, h = 2048, 768
    img = Image.new("RGB", (w, h), (10, 14, 20))
    draw = ImageDraw.Draw(img)
    # Subtle dark aluminum inner bezel frame + recessed divider rules
    draw.rectangle([18, 18, w - 18, h - 18], outline=(48, 56, 68), width=6)
    draw.rectangle([28, 28, w - 28, 152], fill=(22, 16, 18), outline=(170, 42, 34), width=4)
    # Top banner: 湖北襄阳四中 · 体育馆
    f_hdr = load_font(FONT_BLACK, 74)
    hdr = "湖北襄阳四中 · 体育馆"
    bh = draw.textbbox((0, 0), hdr, font=f_hdr)
    draw.text(((w - (bh[2] - bh[0])) / 2, 46), hdr, font=f_hdr, fill=(255, 206, 84))

    # Three crisp score/clock LED panel zones
    panels = [
        (46, 184, 650, 620, "主  队", "84", (255, 76, 46)),
        (688, 184, 1360, 620, "第 4 节", "02:36", (255, 212, 68)),
        (1398, 184, 2002, 620, "客  队", "78", (255, 76, 46)),
    ]
    f_lbl = load_font(FONT_BLACK, 64)
    f_num = load_font(FONT_BLACK, 210)
    f_clk = load_font(FONT_BLACK, 186)
    for x0, y0, x1, y1, lbl, val, col in panels:
        draw.rectangle([x0, y0, x1, y1], fill=(15, 20, 28), outline=(56, 68, 86), width=4)
        bl = draw.textbbox((0, 0), lbl, font=f_lbl)
        lbl_col = (110, 232, 148) if "节" in lbl else (238, 244, 252)
        draw.text((x0 + (x1 - x0 - (bl[2] - bl[0])) / 2, y0 + 28), lbl, font=f_lbl, fill=lbl_col)
        fn = f_clk if ":" in val else f_num
        bv = draw.textbbox((0, 0), val, font=fn)
        draw.text((x0 + (x1 - x0 - (bv[2] - bv[0])) / 2, y0 + 132), val, font=fn, fill=col)

    # 24-second shot clock pill + bottom foul/timeout status bar
    f_sub = load_font(FONT_SANS, 46)
    f_motto = load_font(FONT_SANS, 42)
    draw.rectangle([46, 646, w - 46, 734], fill=(16, 22, 30), outline=(46, 56, 70), width=3)
    draw.text((88, 662), "犯规 3    暂停 2", font=f_sub, fill=(246, 168, 72))
    mid_txt = "24秒: 14    ·    成就最好的自己"
    bm = draw.textbbox((0, 0), mid_txt, font=f_motto)
    draw.text(((w - (bm[2] - bm[0])) / 2, 665), mid_txt, font=f_motto, fill=(138, 228, 178))
    rt_txt = "犯规 4    暂停 1"
    br = draw.textbbox((0, 0), rt_txt, font=f_sub)
    draw.text((w - 88 - (br[2] - br[0]), 662), rt_txt, font=f_sub, fill=(246, 168, 72))

    # Subtle SMD LED matrix pitch scanlines for authentic close-up realism
    for y in range(0, h, 6):
        draw.line([(0, y), (w, y)], fill=(8, 11, 16), width=1)
    img.save(OUT / "gym_scoreboard.png")


def save_calligraphy_plaque(fname, json_path, sub="", bg=(162, 66, 46), fg=(238, 206, 134),
                            border=None, w=2048, h=306, sub_size=48):
    """Render official Mi Fu calligraphy vector loops onto a 2K plaque texture with even-odd holes."""
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    pw, ph = data["plaque_w"], data["plaque_h"]
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    if border:
        draw.rectangle([16, 16, w - 16, h - 16], outline=border, width=10)
    mask = Image.new("L", (w, h), 0)
    top_h = int(h * (0.76 if sub else 1.0))
    scale_x = w / pw
    scale_y = top_h / ph
    sc = min(scale_x, scale_y)
    ox, oy = w * 0.5, top_h * 0.5
    for lp in data["loops"]:
        poly = [(ox + x * sc, oy - y * sc) for x, y in lp["pts"]]
        tmp = Image.new("L", (w, h), 0)
        ImageDraw.Draw(tmp).polygon(poly, fill=255)
        mask = ImageChops.difference(mask, tmp)
    # Embossed cast shadow + gold fill
    sh = ImageChops.offset(mask, 5, 6)
    img.paste((54, 18, 12), (0, 0), sh)
    img.paste(fg, (0, 0), mask)
    if sub:
        f2 = load_font(FONT_SANS, sub_size)
        b2 = draw.textbbox((0, 0), sub, font=f2)
        sw = b2[2] - b2[0]
        draw.text(((w - sw) / 2, top_h + 10), sub, font=f2, fill=fg)
    img.save(OUT / fname)


def save_corridor_lockers():
    """Generate crisp 1024x1024 tileable 2-col x 2-row warm marigold-orange corridor book lockers (1:1 to real photo)."""
    w, h = 1024, 1024
    # Deep burnt-umber frame crevices separating individual locker doors
    img = Image.new("RGB", (w, h), (108, 52, 12))
    draw = ImageDraw.Draw(img)
    cols, rows = 2, 2
    cw, rh = w // cols, h // rows
    # Subtle per-door tonal micro-variation so 60+ lockers in a long corridor never look synthetic
    tints = [(222, 134, 34), (218, 129, 31), (225, 137, 36), (216, 127, 30)]
    for r in range(rows):
        for c in range(cols):
            x0, y0 = c * cw + 7, r * rh + 7
            x1, y1 = (c + 1) * cw - 7, (r + 1) * rh - 7
            base = tints[(r * cols + c) % len(tints)]
            # Subtle vertical studio gradient across each steel door face
            for yy in range(y0, y1):
                frac = (yy - y0) / max(1, y1 - y0)
                sh = 1.04 - 0.11 * frac
                col = (min(255, int(base[0] * sh)), min(255, int(base[1] * sh)), min(255, int(base[2] * sh)))
                draw.line([(x0, yy), (x1, yy)], fill=col)
            # Crisp specular top/left bevel highlight & bottom/right shadow lip
            draw.line([(x0, y0), (x1, y0)], fill=(246, 174, 82), width=3)
            draw.line([(x0, y0), (x0, y1)], fill=(240, 166, 74), width=3)
            draw.line([(x0, y1), (x1, y1)], fill=(154, 80, 18), width=4)
            draw.line([(x1, y0), (x1, y1)], fill=(154, 80, 18), width=4)
            # Small black rotary key-lock plate + silver keyhole on left edge (mid-height, matching real photo!)
            lx0, ly0 = x0 + 36, (y0 + y1) // 2 - 42
            draw.rectangle([lx0, ly0, lx0 + 28, ly0 + 84], fill=(34, 36, 40), outline=(145, 76, 18), width=2)
            draw.ellipse([lx0 + 6, ly0 + 16, lx0 + 22, ly0 + 32], fill=(176, 180, 186), outline=(52, 54, 58), width=1)
            draw.rectangle([lx0 + 12, ly0 + 21, lx0 + 16, ly0 + 28], fill=(24, 26, 30))
            draw.rectangle([lx0 + 6, ly0 + 46, lx0 + 22, ly0 + 74], fill=(20, 22, 26))
            # Crisp 5-slit ventilation louver column in lower-center of door
            vx0, vx1 = (x0 + x1) // 2 - 34, (x0 + x1) // 2 + 34
            vy_start = y0 + int((y1 - y0) * 0.62)
            for k in range(5):
                vy = vy_start + k * 24
                draw.rectangle([vx0, vy, vx1, vy + 9], fill=(116, 58, 12))
                draw.line([(vx0, vy + 10), (vx1, vy + 10)], fill=(244, 168, 72), width=2)
    img.save(OUT / "corridor_lockers_orange.png")


def main():
    # South gate & West gate plaques (authentic Mi Fu calligraphy)
    callig = OUT / "south_gate_calligraphy.json"
    if callig.is_file():
        save_calligraphy_plaque("south_gate_plaque.png", callig, "", bg=(162, 66, 46), fg=(238, 206, 134),
                                border=None, w=2048, h=306)
        save_calligraphy_plaque("west_gate_plaque.png", callig, "成就最好的自己 · 环城南路校区",
                                bg=(58, 54, 48), fg=(238, 206, 126), border=(196, 162, 92), w=2048, h=420, sub_size=50)
    else:
        save_plaque("south_gate_plaque.png", "湖北襄阳四中", "", bg=(146, 46, 36), fg=(235, 198, 112),
                    border=(190, 142, 74), title_size=200, w=2048, h=460)
        save_plaque("west_gate_plaque.png", "湖北襄阳四中", "成就最好的自己 · 环城南路校区",
                    bg=(58, 54, 48), fg=(238, 206, 126), border=(196, 162, 92), title_size=156, sub_size=50)
    save_plaque("shuiyunshu_gate_plaque.png", "水 云 墅", "冠通·水云墅三期 · 桃李湾",
                bg=(42, 48, 52), fg=(232, 202, 132), border=(178, 148, 92), title_size=168, sub_size=52)

    # Authentic campus red-yellow cloth banners
    save_banner("banner_welcome.png", "热烈欢迎各位领导与校友莅临湖北省襄阳市第四中学！")
    save_banner("banner_mingde.png", "博学笃志，切问近思 —— 拼搏百日，圆梦四中！")
    save_banner("banner_lide.png", "成就最好的自己，服务社会，报效祖国")
    save_banner("banner_westgate.png", "文明出行，礼让斑马线 —— 襄阳四中西门")
    save_banner("banner_sports.png", "发展体育运动，增强人民体质 · 青春四中")

    # Retail street shopfront lightboxes (Shuiyunshu Phase 3 east street front)
    save_plaque("shop_beef_noodle.png", "正宗襄阳牛肉面", "牛杂面 · 现炸油条 · 襄阳黄酒",
                bg=(148, 30, 24), fg=(255, 232, 152), border=(240, 198, 92), font_path=FONT_BLACK, title_size=142)
    save_plaque("shop_stationery.png", "状元文具书屋", "教辅资料 · 晨光文具 · 高清图文打印",
                bg=(24, 68, 114), fg=(248, 250, 255), border=(218, 232, 248), font_path=FONT_BLACK, title_size=142)
    save_plaque("shop_bakery.png", "桃李茶饮 · 现烤烘焙", "鲜果茶饮 · 早餐吐司 · 课间轻食",
                bg=(86, 54, 34), fg=(252, 234, 198), border=(218, 182, 126), font_path=FONT_SERIF, title_size=132)
    save_plaque("shop_mart.png", "水云墅 24H 生活超市", "新鲜果蔬 · 日用百货 · 零食饮品",
                bg=(24, 92, 62), fg=(246, 255, 248), border=(194, 238, 212), font_path=FONT_BLACK, title_size=136)
    save_plaque("campus_store_sign.png", "校园超市 · 小卖部", "零食饮品 · 文具百货 · 生活用品",
                bg=(22, 92, 62), fg=(255, 252, 240), border=(244, 232, 196), font_path=FONT_BLACK, title_size=132, sub_size=50, w=1536, h=360)

    # Bus shelter & noticeboards
    save_plaque("bus_stop.png", "襄阳四中西门 · 水云墅三期站", "78路 · 517路 · 539路 · K15路",
                bg=(22, 62, 108), fg=(255, 255, 255), border=(220, 232, 246), font_path=FONT_SANS, title_size=108, sub_size=54)
    save_plaque("notice_honor.png", "襄阳四中 · 高考喜报与荣誉榜", "矢志追梦 · 勇攀高峰 · 荆楚名校",
                bg=(136, 24, 22), fg=(252, 224, 122), border=(224, 182, 82), font_path=FONT_SERIF, title_size=112, sub_size=50)

    # Open book, street signs, corridor book lockers & pergola calligraphy wood
    save_open_book_pages()
    save_pergola_wood()
    save_gym_scoreboard()
    save_corridor_lockers()
    save_street_sign("sign_yuliangping.png", "鱼梁坪大道", "Yuliangping Ave")
    save_street_sign("sign_huancheng.png", "环城南路", "Huancheng S. Rd")
    save_street_sign("sign_yinxing.png", "银杏路", "Yinxing Rd")
    save_street_sign("sign_yinghua.png", "樱花大道", "Yinghua Ave")

    print("Generated", len(list(OUT.glob("*.png"))), "2K architectural signs in", OUT)


if __name__ == "__main__":
    main()
