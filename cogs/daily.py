import os, json, asyncio
import discord
from discord import app_commands
from discord.ext import commands, tasks
from datetime import datetime, time
from zoneinfo import ZoneInfo

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)
DAILY_FP = os.path.join(DATA_DIR, "daily.json")

def load():
    if not os.path.exists(DAILY_FP): return {"enabled": False, "channel": None, "challenges": []}
    return json.load(open(DAILY_FP, "r", encoding="utf-8"))

def save(data):
    json.dump(data, open(DAILY_FP, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

class DailyCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data = load()
        self.task.start()

    @tasks.loop(minutes=1)
    async def task(self):
        now = datetime.now(ZoneInfo("Europe/Berlin"))
        if now.hour == 8 and self.data.get("enabled") and self.data.get("channel"):
            ch = self.bot.get_channel(int(self.data["channel"]))
            if not ch: return
            for chg in self.data["challenges"]:
                await ch.send(f"🏁 **تحدي اليوم:** {chg['text']} — جائزة: {chg['reward']} نقطة")

    @app_commands.command(name="daily_enable", description="تشغيل تحديات يومية")
    async def daily_enable(self, interaction: discord.Interaction, channel: discord.TextChannel):
        self.data.update({"enabled": True, "channel": channel.id})
        save(self.data)
        await interaction.response.send_message("✅ تم تفعيل التحديات اليومية.", ephemeral=True)

    @app_commands.command(name="daily_add", description="إضافة تحدي جديد")
    async def daily_add(self, interaction: discord.Interaction, text: str, reward: int = 50):
        self.data["challenges"].append({"text": text, "reward": reward})
        save(self.data)
        await interaction.response.send_message("🆕 تمت إضافة التحدي!", ephemeral=True)

async def setup(bot):
    await bot.add_cog(DailyCog(bot))
