import os, json, random, re
import discord
from discord import app_commands
from discord.ext import commands

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)
SMART_FP = os.path.join(DATA_DIR, "smart.json")

def load():
    if not os.path.exists(SMART_FP): return {"enabled_channels": []}
    return json.load(open(SMART_FP, "r", encoding="utf-8"))

def save(d): json.dump(d, open(SMART_FP, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

class SmartCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.data = load()

    def in_enabled(self, channel_id): return channel_id in self.data["enabled_channels"]

    @app_commands.command(name="smart_enable", description="تفعيل الردود الذكية بقنوات محددة")
    async def smart_enable(self, interaction: discord.Interaction, channels: str):
        ids = [int(ch.id) for ch in interaction.channel_mentions]
        self.data["enabled_channels"].extend(ids)
        save(self.data)
        await interaction.response.send_message("✅ تم تفعيل الردود الذكية.", ephemeral=True)

    @commands.Cog.listener()
    async def on_message(self, msg: discord.Message):
        if msg.author.bot or not self.in_enabled(msg.channel.id): return
        content = msg.content.lower()
        if re.search(r"سلام|hi|hello", content): await msg.reply("وعليكم السلام 🤍", mention_author=False)
        elif re.search(r"كيفك|عامل ايه|how are you", content): await msg.reply("تمام وانت؟ 😄", mention_author=False)
        elif "شكرا" in content or "thx" in content: await msg.reply("العفو 🙏", mention_author=False)
        elif "نكتة" in content: await msg.reply(random.choice(["😂 مرة واحد راح...", "🤣 مش فاضي للنكت اليوم!"]))
        elif "احبك" in content: await msg.reply("وانا كمان 😳", mention_author=False)

async def setup(bot):
    await bot.add_cog(SmartCog(bot))
