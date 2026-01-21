# bot.py
import os
import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")

intents = discord.Intents.all()

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)

# ================= COG LOADER =================

async def load_cogs():
    if not os.path.exists("cogs"):
        print("⚠️ cogs folder not found")
        return

    for file in os.listdir("cogs"):
        if file.endswith(".py"):
            try:
                await bot.load_extension(f"cogs.{file[:-3]}")
                print(f"✅ Loaded cog: {file}")
            except Exception as e:
                print(f"❌ Failed to load {file}: {e}")

# ================= EVENTS =================

@bot.event
async def on_ready():
    await load_cogs()          # 🔥 تحميل كل الأوامر (roles / tickets / إلخ)
    await bot.tree.sync()      # 🔥 مزامنة أوامر السلاش
    print(f"✅ Logged in as {bot.user}")
    print("✅ Slash commands synced")

# ================= SLASH COMMANDS =================

@bot.tree.command(name="ping", description="Check bot latency")
async def ping(interaction: discord.Interaction):
    await interaction.response.send_message(
        f"🏓 Pong! `{round(bot.latency * 1000)}ms`"
    )

@bot.tree.command(name="say", description="Bot sends a message")
async def say(
    interaction: discord.Interaction,
    message: str
):
    await interaction.response.send_message("✅ Sent!", ephemeral=True)
    await interaction.channel.send(message)

# ================= PREFIX COMMAND =================

@bot.command()
async def ping2(ctx):
    await ctx.send("🏓 Pong (prefix)")

# ================= RUN =================

def run_bot():
    bot.run(TOKEN)
