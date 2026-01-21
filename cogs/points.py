import os, json, asyncio
from typing import Dict
import discord
from discord import app_commands
from discord.ext import commands

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)
POINTS_FP = os.path.join(DATA_DIR, "points.json")

def load_points() -> Dict[str, int]:
    if not os.path.exists(POINTS_FP): return {}
    try:
        return json.loads(open(POINTS_FP, "r", encoding="utf-8").read())
    except Exception:
        return {}

def save_points(data: Dict[str, int]):
    try:
        with open(POINTS_FP, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

class PointsCog(commands.Cog):
    """Economy بسيطة بالنقاط."""
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.points = load_points()

    def add(self, user_id: int, amount: int):
        uid = str(user_id)
        self.points[uid] = self.points.get(uid, 0) + amount
        save_points(self.points)

    def get(self, user_id: int) -> int:
        return int(self.points.get(str(user_id), 0))

    @app_commands.command(name="points", description="نقاطك الحالية")
    async def points_cmd(self, interaction: discord.Interaction):
        await interaction.response.send_message(f"لديك **{self.get(interaction.user.id)}** نقطة.", ephemeral=True)

    @app_commands.command(name="points_top", description="أعلى 10")
    async def points_top(self, interaction: discord.Interaction):
        if not self.points:
            return await interaction.response.send_message("لا يوجد نقاط بعد.", ephemeral=True)
        items = sorted(self.points.items(), key=lambda kv: kv[1], reverse=True)[:10]
        lines = []
        for i,(uid,pt) in enumerate(items, start=1):
            lines.append(f"**{i}.** <@{uid}> — {pt}")
        await interaction.response.send_message("\n".join(lines), ephemeral=False)

async def setup(bot: commands.Bot):
    await bot.add_cog(PointsCog(bot))
