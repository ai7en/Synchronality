"""Генерирует растровый шрифт (атлас) из DejaVu Sans: romsync/assets/font.z + font.json.
Нужен только при сборке; на устройстве PIL/SDL_ttf не требуются."""
import json, sys, zlib
from PIL import Image, ImageDraw, ImageFont
D = "/usr/share/fonts/truetype/dejavu/"
FONTS = {}
for lv, (a, b, c) in enumerate(((13, 16, 22), (15, 19, 24), (17, 22, 26))):
    suf = "" if lv == 0 else str(lv)
    FONTS["S" + suf] = ("DejaVuSans.ttf", a)
    FONTS["M" + suf] = ("DejaVuSans.ttf", b)
    FONTS["MB" + suf] = ("DejaVuSans-Bold.ttf", b)
    FONTS["L" + suf] = ("DejaVuSans-Bold.ttf", c)
chars = [chr(c) for c in range(32, 127)] + [chr(c) for c in range(0x410, 0x450)] + ["Ё", "ё", "«", "»", "—", "–", "…", "•", "×", "↑", "↓", "←", "→", "✓", "≠", "№", "°", "▲", "▼", "■"]
W = 1024
atlas = Image.new("L", (W, 2048), 0)
meta = {}
x = y = rowh = 0
for key, (fn, size) in FONTS.items():
    font = ImageFont.truetype(D + fn, size)
    asc, desc = font.getmetrics()
    meta[key] = {"asc": asc, "h": asc + desc, "g": {}}
    for ch in chars:
        l, t, r, b = font.getbbox(ch, anchor="ls")
        w, h = max(1, r - l), max(1, b - t)
        if x + w + 2 > W:
            x, y, rowh = 0, y + rowh + 1, 0
        d = ImageDraw.Draw(atlas)
        d.text((x - l, y - t), ch, font=font, fill=255, anchor="ls")
        meta[key]["g"][str(ord(ch))] = [x, y, w, h, l, t, round(font.getlength(ch))]
        x += w + 2
        rowh = max(rowh, h)
H = y + rowh + 2
atlas = atlas.crop((0, 0, W, H))
rgba = bytearray()
for a in atlas.tobytes():
    rgba += bytes((255, 255, 255, a))
meta["size"] = [W, H]
out = sys.argv[1]
open(out + "/font.z", "wb").write(zlib.compress(bytes(rgba), 9))
json.dump(meta, open(out + "/font.json", "w"), separators=(",", ":"))
print("atlas", W, H)
