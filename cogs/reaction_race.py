import os, json, random, asyncio
from typing import Dict, Any, Optional, List
import discord
from discord import app_commands
from discord.ext import commands, tasks

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)
RX_FP = os.path.join(DATA_DIR, "games_react.json")

DEFAULT_PACK = {
    "pack": "emoji",
    "items": [("🍎","apple"), ("🐶","dog"), ("🚗","car"), ("🎮","game"), ("🌙","moon")]
}

def load_state() -> Dict[str, Any]:
    if not os.path.exists(RX_FP):
        return {"enabled": False, "channel_id": None, "time_limit": 25, "pack": "emoji", "packs": {"emoji": DEFAULT_PACK}}
    try:
        return json.loads(open(RX_FP, "r", encoding="utf-8").read())
    except Exception:
        return {"enabled": False, "channel_id": None, "time_limit": 25, "pack": "emoji", "packs": {"emoji": DEFAULT_PACK}}

def save_state(s: Dict[str, Any]):
    with open(RX_FP, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)

class ReactionRaceCog(commands.Cog):
    """Reaction Race أوتومات: ينشر تحدي جديد فورًا بعد إجابة صحيحة."""
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.state = load_state()
        self.current_answer: Optional[str] = None
        self.current_players_block: Dict[int,bool] = {}
        self.loop_task.start()

    def cog_unload(self):
        self.loop_task.cancel()

    def get_pack(self) -> List[tuple]:
        packs = self.state.get("packs", {})
        p = packs.get(self.state.get("pack","emoji"), DEFAULT_PACK)
        return p.get("items", [])

    async def post_round(self, ch: discord.TextChannel):
        items = self.get_pack()
        if not items: return
        emoji, ans = random.choice(items)
        self.current_answer = ans.lower()
        self.current_players_block.clear()
        await ch.send(f"⚡ **Reaction Race** — اكتب وصف هذا الرمز/الصورة بسرعة!\n> {emoji}\n(المهلة: {self.state.get('time_limit',25)} ثانية)")

    @tasks.loop(seconds=2)
    async def loop_task(self):
        if not self.state.get("enabled") or not self.state.get("channel_id"):
            return
        ch = self.bot.get_channel(int(self.state["channel_id"]))
        if not isinstance(ch, discord.TextChannel):
            return
        # إذا لا يوجد جولة نشطة -> ابدأ واحدة
        if self.current_answer is None:
            await self.post_round(ch)
            # مؤقت انتهاء الجولة
            async def end_in():
                await asyncio.sleep(self.state.get("time_limit",25))
                if self.current_answer is not None:
                    await ch.send(f"⏱️ انتهت الجولة بدون فائز. الإجابة: **{self.current_answer}**")
                    self.current_answer = None
            asyncio.create_task(end_in())

    @loop_task.before_loop
    async def before_loop(self):
        await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot: return
        if not self.state.get("enabled"): return
        if not self.state.get("channel_id"): return
        if message.channel.id != int(self.state["channel_id"]): return
        if self.current_answer is None: return

        # أول إجابة صحيحة تربح
        if message.content.strip().lower() == self.current_answer:
            # أعط نقاط
            points_cog = self.bot.get_cog("PointsCog")
            if points_cog:
                try: points_cog.add(message.author.id, 5)
                except Exception: pass
            await message.channel.send(f"✅ {message.author.mention} إجابة صحيحة! +5 نقاط")
            self.current_answer = None  # ينطلق التحدي التالي تلقائيًا في اللوب

    @app_commands.command(name="rx_enable", description="تشغيل Reaction Race بقناة محددة")
    @app_commands.describe(channel="القناة", time_limit="المهلة بالثواني", pack="emoji|images")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def rx_enable(self, interaction: discord.Interaction, channel: discord.TextChannel, time_limit: int = 25, pack: str = "emoji"):
        self.state["enabled"] = True
        self.state["channel_id"] = channel.id
        self.state["time_limit"] = max(5, min(time_limit, 120))
        self.state["pack"] = pack
        save_state(self.state)
        self.current_answer = None
        await interaction.response.send_message(f"✅ Reaction Race ON في {channel.mention}", ephemeral=True)

    @app_commands.command(name="rx_disable", description="إيقاف Reaction Race")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def rx_disable(self, interaction: discord.Interaction):
        self.state["enabled"] = False
        save_state(self.state)
        self.current_answer = None
        await interaction.response.send_message("⏹️ Reaction Race OFF", ephemeral=True)

async def setup(bot: commands.Bot):
    await bot.add_cog(ReactionRaceCog(bot))
