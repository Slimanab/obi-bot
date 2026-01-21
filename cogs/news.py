# cogs/news.py
import json
from pathlib import Path
import discord
from discord.ext import commands, tasks
from discord import app_commands
import feedparser

DATA_FP = Path("data/news.json")
def load_state():
    if DATA_FP.exists():
        try: return json.loads(DATA_FP.read_text(encoding="utf-8"))
        except: pass
    return {"channel_id": None, "feeds": {}, "seen": []}
def save_state(state: dict):
    DATA_FP.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

class NewsCog(commands.GroupCog, name="news", description="أوامر أخبار الألعاب (RSS)"):
    def __init__(self, bot):
        super().__init__()
        self.bot = bot
        self.state = load_state()
        self._seen = set(self.state.get("seen", []))
        self.poll_news.start()

    def cog_unload(self):
        self.poll_news.cancel()
        self.state["seen"] = list(self._seen)
        save_state(self.state)

    @app_commands.command(name="setup", description="تحديد قناة الأخبار")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def setup_cmd(self, i: discord.Interaction, channel: discord.TextChannel):
        self.state["channel_id"] = channel.id
        save_state(self.state)
        await i.response.send_message(f"✅ تم ضبط قناة الأخبار: {channel.mention}", ephemeral=True)

    @app_commands.command(name="add", description="إضافة مصدر RSS")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def add_cmd(self, i: discord.Interaction, name: str, url: str):
        self.state["feeds"][name] = url
        save_state(self.state)
        await i.response.send_message(f"✅ أُضيف المصدر **{name}**", ephemeral=True)

    @app_commands.command(name="list", description="عرض مصادر RSS")
    async def list_cmd(self, i: discord.Interaction):
        feeds = self.state["feeds"]
        if not feeds: return await i.response.send_message("لا توجد مصادر بعد.", ephemeral=True)
        lines = [f"• **{n}** → <{u}>" for n, u in feeds.items()]
        await i.response.send_message("\n".join(lines), ephemeral=True)

    @app_commands.command(name="remove", description="إزالة مصدر RSS")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def remove_cmd(self, i: discord.Interaction, name: str):
        if name in self.state["feeds"]:
            self.state["feeds"].pop(name); save_state(self.state)
            await i.response.send_message(f"🗑️ حُذف المصدر **{name}**", ephemeral=True)
        else:
            await i.response.send_message("⚠️ المصدر غير موجود.", ephemeral=True)

    @app_commands.command(name="now", description="سحب الأخبار الآن وإرسال الجديد")
    async def now_cmd(self, i: discord.Interaction):
        sent = await self._poll_once(i.guild)
        await i.response.send_message(f"تم إرسال **{sent}** خبر جديد.", ephemeral=True)

    @tasks.loop(minutes=10)
    async def poll_news(self):
        await self.bot.wait_until_ready()
        for guild in self.bot.guilds:
            try: await self._poll_once(guild)
            except Exception as e: print("News poll error:", e)

    async def _poll_once(self, guild: discord.Guild) -> int:
        ch_id = self.state.get("channel_id")
        if not ch_id: return 0
        ch = guild.get_channel(ch_id)
        if not ch: return 0

        total = 0
        for name, url in self.state["feeds"].items():
            feed = feedparser.parse(url)
            for entry in feed.entries[:6]:
                uid = getattr(entry, "id", None) or getattr(entry, "link", None) or str(entry)
                if uid in self._seen: continue
                title = getattr(entry, "title", "Untitled")
                link  = getattr(entry, "link", "")
                try:
                    await ch.send(f"📰 **{name}** — {title}\n<{link}>")
                    self._seen.add(uid); total += 1
                except Exception: pass
        if total:
            self.state["seen"] = list(self._seen); save_state(self.state)
        return total

async def setup(bot: commands.Bot):
    await bot.add_cog(NewsCog(bot))
