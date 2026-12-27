#!/usr/bin/env python3
"""Generate crisp 2K architectural signage, cloth banners, book calligraphy, and road signs via Pillow."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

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
    # Red engraved page border frames (matching real photo!)
    for x0, x1 in [(70, w // 2 - 70), (w // 2 + 70, w - 70)]:
        draw.rectangle([x0, 70, x1, h - 70], outline=(168, 42, 34), width=14)
        draw.rectangle([x0 + 26, 96, x1 - 26, h - 96], outline=(168, 42, 34), width=5)

    font = load_font(FONT_SERIF, 210)
    # Left page: 追 求 / 卓 越 (two vertical columns)
    left_cols = [("追", "求"), ("卓", "越")]
    for ci, col in enumerate(left_cols):
        cx = 340 + ci * 310
        for ri, ch in enumerate(col):
            cy = 240 + ri * 400
            draw.text((cx, cy), ch, font=font, fill=(115, 34, 28))
    # Right page: 崇 尚 / 科 学
    right_cols = [("崇", "尚"), ("科", "学")]
    for ci, col in enumerate(right_cols):
        cx = w // 2 + 230 + ci * 310
        for ri, ch in enumerate(col):
            cy = 240 + ri * 400
            draw.text((cx, cy), ch, font=font, fill=(115, 34, 28))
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


def main():
    # South gate & West gate plaques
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

    # Open book, street signs & pergola calligraphy wood
    save_open_book_pages()
    save_pergola_wood()
    save_gym_scoreboard()
    save_street_sign("sign_yuliangping.png", "鱼梁坪大道", "Yuliangping Ave")
    save_street_sign("sign_huancheng.png", "环城南路", "Huancheng S. Rd")
    save_street_sign("sign_yinxing.png", "银杏路", "Yinxing Rd")
    save_street_sign("sign_yinghua.png", "樱花大道", "Yinghua Ave")

    print("Generated", len(list(OUT.glob("*.png"))), "2K architectural signs in", OUT)


if __name__ == "__main__":
    main()
