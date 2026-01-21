# cogs/media.py
import os, math, random, textwrap
from pathlib import Path
from typing import Tuple
from PIL import Image, ImageDraw, ImageFont
import discord
from discord.ext import commands
from discord import app_commands

OUT_DIR = Path("data/media")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# خطوط عربية/إنجليزية محتملة
def pick_font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        "C:\\Windows\\Fonts\\arial.ttf",
        "C:\\Windows\\Fonts\\segoeui.ttf",
        "C:\\Windows\\Fonts\\times.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",  # يدعم العربية
        "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",  # يدعم العربية
    ]
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size=size)
            except Exception:
                pass
    return ImageFont.load_default()

def parse_ratio(ratio: str) -> Tuple[int, int]:
    try:
        a, b = ratio.split(":")
        return int(a), int(b)
    except Exception:
        return 16, 9

def hex_to_rgb(hx: str) -> Tuple[int, int, int]:
    hx = hx.strip().lstrip("#")
    if len(hx) == 3:
        hx = "".join(c*2 for c in hx)
    try:
        return tuple(int(hx[i:i+2], 16) for i in (0,2,4))
    except Exception:
        return (96, 165, 250)

def draw_gradient(bg: Image.Image, base: Tuple[int,int,int], top_color=(20,20,20)):
    w, h = bg.size
    r1,g1,b1 = top_color
    r2,g2,b2 = base
    for y in range(h):
        t = y / h
        col = (int(r1*(1-t)+r2*t), int(g1*(1-t)+g2*t), int(b1*(1-t)+b2*t))
        ImageDraw.Draw(bg).line([(0,y),(w,y)], fill=col)

def draw_icon(draw: ImageDraw.ImageDraw, center: Tuple[int,int], name: str, size: int, color: Tuple[int,int,int]):
    cx, cy = center
    if name.lower() == "car":
        draw.rounded_rectangle([cx-size, cy-size//2, cx+size, cy+size//2], radius=20, fill=color)
        r = size//3
        draw.ellipse([cx - size//1.5 - r, cy + size//2 - r, cx - size//1.5 + r, cy + size//2 + r], fill=(20,20,20))
        draw.ellipse([cx + size//1.5 - r, cy + size//2 - r, cx + size//1.5 + r, cy + size//2 + r], fill=(20,20,20))
    elif name.lower() == "heart":
        s = size
        draw.pieslice([cx-s, cy-s, cx, cy], 180, 360, fill=color)
        draw.pieslice([cx, cy-s, cx+s, cy], 180, 360, fill=color)
        draw.polygon([ (cx-s,cy), (cx+s,cy), (cx,cy+s) ], fill=color)
    elif name.lower() == "star":
        points = []
        for i in range(10):
            angle = i * math.pi/5
            r = size if i%2==0 else size//2
            x = cx + int(r*math.sin(angle))
            y = cy - int(r*math.cos(angle))
            points.append((x,y))
        draw.polygon(points, fill=color)
    elif name.lower() == "sword":
        draw.rectangle([cx-10, cy-size, cx+10, cy+size//2], fill=color)
        draw.rectangle([cx-25, cy+size//2, cx+25, cy+size//2+15], fill=(60,40,20))
    else:
        draw.rounded_rectangle([cx-size, cy-size, cx+size, cy+size], radius=20, fill=color)

def draw_multiline_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, box_width: int, start_xy: Tuple[int,int], fill=(255,255,255)):
    lines = []
    for paragraph in text.split("\n"):
        lines.extend(textwrap.wrap(paragraph, width=20))
    x, y = start_xy
    for line in lines:
        bbox = draw.textbbox((0,0), line, font=font)
        tw = bbox[2]-bbox[0]
        th = bbox[3]-bbox[1]
        draw.text((x + 3 + (box_width-tw)//2, y + 3), line, font=font, fill=(0,0,0))  # ظل
        draw.text((x + (box_width-tw)//2, y), line, font=font, fill=fill)
        y += th + 5

def make_banner(
    text: str,
    ratio: str = "16:9",
    mode: str = "text",
    icon: str = "car",
    color_hex: str = "#60a5fa"
) -> Path:
    ar, br = parse_ratio(ratio)
    W = 1280
    H = int(W * br / ar)
    bg = Image.new("RGB", (W, H), (20, 24, 34))
    base = hex_to_rgb(color_hex)
    draw_gradient(bg, base)

    draw = ImageDraw.Draw(bg)

    if mode in ("image", "both"):
        draw_icon(draw, (W//2, H//2 - 60), icon, size=min(W,H)//6, color=base)

    if mode in ("text", "both") and text.strip():
        font = pick_font(size=int(H*0.12))
        draw_multiline_text(draw, text, font, box_width=W-100, start_xy=(50, H//2 + 60))

    fn = f"banner_{mode}_{icon}_{ar}x{br}_{random.randint(1000,9999)}.png"
    out = OUT_DIR / fn
    bg.save(out, "PNG")
    return out

class MediaCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="banner_make", description="صمّم صورة: نص/أيقونة/الاثنين (بدون إنترنت)")
    @app_commands.describe(
        text="النص (اختياري لو mode=image)",
        ratio="نسبة مثل 16:9 أو 1:1 أو 9:16",
        mode="text | image | both",
        icon="car | heart | star | sword | …",
        color="#RRGGBB لون أساسي"
    )
    async def banner_make(
        self,
        i: discord.Interaction,
        text: str = "",
        ratio: str = "16:9",
        mode: str = "text",
        icon: str = "car",
        color: str = "#60a5fa",
    ):
        await i.response.defer(thinking=True)
        try:
            path = make_banner(text, ratio=ratio, mode=mode, icon=icon, color_hex=color)
        except Exception as e:
            return await i.followup.send(f"❌ خطأ في التوليد: {e}", ephemeral=True)
        await i.followup.send(file=discord.File(path), ephemeral=False)

async def setup(bot: commands.Bot):
    await bot.add_cog(MediaCog(bot))
