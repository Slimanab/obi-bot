import os, json, random, asyncio
from typing import Dict, Any, Optional, Set
import discord
from discord import app_commands
from discord.ext import commands, tasks

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)
TRIVIA_FP = os.path.join(DATA_DIR, "trivia.json")

def load_state() -> Dict[str, Any]:
    if not os.path.exists(TRIVIA_FP):
        return {"enabled": False, "channel_id": None, "time_limit": 30, "category": "any", "difficulty": "easy"}
    try:
        return json.loads(open(TRIVIA_FP, "r", encoding="utf-8").read())
    except Exception:
        return {"enabled": False, "channel_id": None, "time_limit": 30, "category": "any", "difficulty": "easy"}

def save_state(s: Dict[str, Any]):
    with open(TRIVIA_FP, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)

# بنك أسئلة بسيط (ممكن توسّعه لاحقًا)
QA_BANK = [
    ("عاصمة فرنسا؟", ["باريس","paris"]),
    ("أكبر كوكب بالمجموعة الشمسية؟", ["المشتري","jupiter"]),
    ("لغة بايثون طوّرها؟ (الاسم الأول)", ["guido","غويدو","جيدو"]),
]

class TriviaCog(commands.Cog):
    """Trivia تلقائي. لكل عضو 3 محاولات غلط/سؤال."""
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.state = load_state()
        self.current_q: Optional[tuple] = None
        self.tries_left: Dict[int, int] = {}
        self.answered_correct: Set[int] = set()
        self.loop_task.start()

    def cog_unload(self):
        self.loop_task.cancel()

    async def post_question(self, ch: discord.TextChannel):
        self.current_q = random.choice(QA_BANK)
        self.tries_left.clear()
        self.answered_correct.clear()
        await ch.send(f"❓ **Trivia** — {self.current_q[0]}\n(المهلة: {self.state.get('time_limit',30)} ث + 3 محاولات/شخص)")

    @tasks.loop(seconds=2)
    async def loop_task(self):
        if not self.state.get("enabled") or not self.state.get("channel_id"):
            return
        ch = self.bot.get_channel(int(self.state["channel_id"]))
        if not isinstance(ch, discord.TextChannel):
            return
        if self.current_q is None:
            await self.post_question(ch)
            async def end_in():
                await asyncio.sleep(self.state.get("time_limit",30))
                if self.current_q is not None:
                    _, answers = self.current_q
                    await ch.send(f"⏱️ الوقت انتهى! الإجابة: **{answers[0]}**")
                    self.current_q = None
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
        if self.current_q is None: return

        uid = message.author.id
        if uid in self.answered_correct:
            return
        left = self.tries_left.get(uid, 3)
        if left <= 0:
            return
        guess = message.content.strip().lower()
        _, answers = self.current_q
        if any(guess == a.lower() for a in answers):
            self.answered_correct.add(uid)
            # نقاط
            points_cog = self.bot.get_cog("PointsCog")
            if points_cog:
                try: points_cog.add(uid, 5)
                except Exception: pass
            await message.channel.send(f"✅ {message.author.mention} صح! +5 نقاط")
            # انهي السؤال فور وجود فائز أول:
            self.current_q = None
        else:
            left -= 1
            self.tries_left[uid] = left
            if left <= 0:
                await message.channel.send(f"❌ {message.author.mention} محاولة فاشلة (انتهت محاولاتك لهذا السؤال)")
            else:
                await message.channel.send(f"❌ {message.author.mention} خطأ — تبقّى {left}")

    @app_commands.command(name="trivia_enable", description="تشغيل Trivia تلقائي")
    @app_commands.describe(channel="القناة", time_limit="المهلة بالثواني", category="أي", difficulty="easy|medium|hard")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def trivia_enable(self, interaction: discord.Interaction, channel: discord.TextChannel, time_limit: int = 30, category: str = "any", difficulty: str = "easy"):
        self.state.update({
            "enabled": True,
            "channel_id": channel.id,
            "time_limit": max(10, min(time_limit, 180)),
            "category": category,
            "difficulty": difficulty
        })
        save_state(self.state)
        self.current_q = None
        await interaction.response.send_message(f"✅ Trivia ON في {channel.mention}", ephemeral=True)

    @app_commands.command(name="trivia_disable", description="إيقاف Trivia")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def trivia_disable(self, interaction: discord.Interaction):
        self.state["enabled"] = False
        save_state(self.state)
        self.current_q = None
        await interaction.response.send_message("⏹️ Trivia OFF", ephemeral=True)

async def setup(bot: commands.Bot):
    await bot.add_cog(TriviaCog(bot))
