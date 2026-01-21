# cogs/qotd.py
import json, random
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import discord
from discord.ext import commands, tasks
from discord import app_commands

DATA_FP = Path("data/qotd.json")
BERLIN = ZoneInfo("Europe/Berlin")

def load_q():
    if DATA_FP.exists():
        try: return json.loads(DATA_FP.read_text(encoding="utf-8"))
        except: pass
    return {"quotes": [
        "Stay humble. 🧠",
        "One step at a time.",
        "Discipline beats motivation.",
        "Fail, learn, repeat. 🔁",
    ], "channel_id": None}

def save_q(d: dict):
    DATA_FP.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")

class QOTDCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.state = load_q()
        self.task.start()

    def cog_unload(self):
        self.task.cancel()
        save_q(self.state)

    @app_commands.command(name="qod_set_channel", description="تحديد قناة مقولة اليوم اليومية")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def qod_set_channel(self, i: discord.Interaction, channel: discord.TextChannel):
        self.state["channel_id"] = channel.id; save_q(self.state)
        await i.response.send_message(f"✅ تم ضبط قناة QOTD: {channel.mention}", ephemeral=True)

    @app_commands.command(name="qod_add", description="إضافة مقولة جديدة")
    async def qod_add(self, i: discord.Interaction, text: str):
        self.state["quotes"].append(text.strip()); save_q(self.state)
        await i.response.send_message("✅ أُضيفت المقولة.", ephemeral=True)

    @app_commands.command(name="qod_list", description="عرض عدد المقولات")
    async def qod_list(self, i: discord.Interaction):
        await i.response.send_message(f"لديك **{len(self.state['quotes'])}** مقولات.", ephemeral=True)

    @app_commands.command(name="qod_now", description="أرسل مقولة الآن في قناة QOTD")
    async def qod_now(self, i: discord.Interaction):
        ch_id = self.state.get("channel_id"); 
        if not ch_id: return await i.response.send_message("⚠️ لم يتم ضبط قناة QOTD.", ephemeral=True)
        ch = i.guild.get_channel(ch_id)
        if not ch: return await i.response.send_message("⚠️ قناة QOTD غير موجودة.", ephemeral=True)
        quote = random.choice(self.state["quotes"])
        await ch.send(f"🗓️ **Quote of the Day**\n> {quote}")
        await i.response.send_message("✅ تم الإرسال.", ephemeral=True)

    @tasks.loop(minutes=1)
    async def task(self):
        now = datetime.now(BERLIN)
        if now.hour == 9 and now.minute == 0:
            for g in self.bot.guilds:
                ch_id = self.state.get("channel_id")
                if not ch_id: continue
                ch = g.get_channel(ch_id)
                if not ch: continue
                try:
                    quote = random.choice(self.state["quotes"])
                    await ch.send(f"🗓️ **Quote of the Day**\n> {quote}")
                except Exception: pass

    @task.before_loop
    async def _wait(self):
        await self.bot.wait_until_ready()

async def setup(bot: commands.Bot):
    await bot.add_cog(QOTDCog(bot))
