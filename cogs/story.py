import os, json, asyncio
from discord.ext import commands, tasks
from discord import app_commands
import discord, random

OPENERS = [
    "في ليلةٍ عاصفة، تلقّيتَ رسالة بدون اسم: «لا تذهب إلى المعبد القديم».",
    "استيقظتَ على همسات تأتي من المرآة… وكأنها تعرف اسمك.",
    "في سوق المدينة، عرض عليك رجل غريب خريطة كنز مقابل وعدٍ غامض.",
]

BRANCHES = {
    "L": "اخترت الطريق اليسار: ممرٌ ضيق تفوح منه رائحة البخور والذكريات.",
    "R": "اتجهت يمينًا: ساحة واسعة تتوسطها نافورة وكلمات منقوشة بحجر قديم.",
}

class StoryCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.sessions = {}  # guild_id -> {"channel_id":..., "text":[...], "round":1}

    @app_commands.command(name="story_auto_start", description="ابدأ قصة من تأليف البوت والتصويت عليها")
    @app_commands.describe(channel="القناة")
    async def story_auto_start(self, i: discord.Interaction, channel: discord.TextChannel):
        opener = random.choice(OPENERS)
        self.sessions[i.guild_id] = {"channel_id": channel.id, "text": [opener], "round": 1}
        msg = await channel.send(f"📖 **الفصل 1**\n{opener}\n\nصوّتوا: ⬅️ أو ➡️ خلال 60 ثانية.")
        await msg.add_reaction("⬅️")
        await msg.add_reaction("➡️")

        await i.response.send_message("✅ بدأت القصة!", ephemeral=True)
        # جدولة جولة بعد 60 ثانية
        self.bot.loop.create_task(self._next_after_delay(i.guild, msg, 60))

    async def _next_after_delay(self, guild: discord.Guild, msg: discord.Message, seconds: int):
        await discord.utils.sleep_until(discord.utils.utcnow() + discord.utils.timedelta(seconds=seconds))
        # احسب التصويت
        msg = await msg.channel.fetch_message(msg.id)
        left = 0; right = 0
        for r in msg.reactions:
            if str(r.emoji) == "⬅️":
                left = r.count - 1
            elif str(r.emoji) == "➡️":
                right = r.count - 1
        choice = "L" if left >= right else "R"

        s = self.sessions.get(guild.id)
        if not s: return
        s["text"].append(BRANCHES[choice])
        s["round"] += 1

        nxt = await msg.channel.send(f"📖 **الفصل {s['round']}**\n{BRANCHES[choice]}\n\nصوّتوا خلال 60 ثانية.")
        await nxt.add_reaction("⬅️")
        await nxt.add_reaction("➡️")
        # كرّر 3 فصول مثلاً
        if s["round"] < 4:
            self.bot.loop.create_task(self._next_after_delay(guild, nxt, 60))
        else:
            await msg.channel.send("🏁 **النهاية المؤقتة!** شكراً للتصويت. يمكنكم بدء قصة جديدة بـ /story_auto_start")

async def setup(bot):
    await bot.add_cog(StoryCog(bot))
