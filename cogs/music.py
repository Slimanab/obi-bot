# cogs/music.py
import os
import asyncio
import time
from collections import deque
from typing import Optional, Deque

import discord
from discord import app_commands
from discord.ext import commands
import yt_dlp

# ---------- إعدادات عامة ----------
FFMPEG_BIN = r"C:\Users\Admin\Desktop\ffmpeg-8.0.1-full_build\bin\ffmpeg.exe"


BASE_BEFORE = "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
# لتخفيف السوالف من ffmpeg
FFMPEG_BEFORE = f"{BASE_BEFORE} -loglevel error"

YTDLP_OPTS = {
    "format": "bestaudio/best",
    "quiet": True,
    "noplaylist": True,
    "default_search": "ytsearch",
    "extract_flat": False,
    "jsruntimes": ["node"],
}

# ---------- أدوات تفاعل آمنة ----------
async def safe_defer(i: discord.Interaction, *, ephemeral: bool = True):
    try:
        if not i.response.is_done():
            await i.response.defer(ephemeral=ephemeral, thinking=False)
    except (discord.InteractionResponded, discord.NotFound):
        pass

async def safe_send(
    i: discord.Interaction,
    content: Optional[str] = None,
    *,
    embed: Optional[discord.Embed] = None,
    ephemeral: bool = True,
):
    try:
        if not i.response.is_done():
            await i.response.send_message(content=content, embed=embed, ephemeral=ephemeral)
        else:
            await i.followup.send(content=content, embed=embed, ephemeral=ephemeral)
    except discord.InteractionResponded:
        try:
            await i.followup.send(content=content, embed=embed, ephemeral=ephemeral)
        except Exception:
            pass
    except discord.NotFound:
        try:
            if i.channel:
                await i.channel.send(content or "تم.", embed=embed)
        except Exception:
            pass

# ---------- View الأزرار ----------
class MusicControls(discord.ui.View):
    def __init__(self, cog: "MusicCog", guild_id: int, announce_channel_id: Optional[int]):
        super().__init__(timeout=None)
        self.cog = cog
        self.guild_id = guild_id
        self.announce_channel_id = announce_channel_id

    @discord.ui.button(label="⏯️ Play/Pause", style=discord.ButtonStyle.primary, row=0)
    async def play_pause(self, i: discord.Interaction, _: discord.ui.Button):
        await self.cog._btn_play_pause(i)

    @discord.ui.button(label="⏭️ Skip", style=discord.ButtonStyle.secondary, row=0)
    async def skip(self, i: discord.Interaction, _: discord.ui.Button):
        await self.cog._btn_skip(i)

    @discord.ui.button(label="⏹️ Stop", style=discord.ButtonStyle.danger, row=0)
    async def stop(self, i: discord.Interaction, _: discord.ui.Button):
        await self.cog._btn_stop(i)

    @discord.ui.button(label="🔊 Vol +", style=discord.ButtonStyle.success, row=1)
    async def vol_up(self, i: discord.Interaction, _: discord.ui.Button):
        await self.cog._btn_volume(i, +0.1)

    @discord.ui.button(label="🔉 Vol −", style=discord.ButtonStyle.success, row=1)
    async def vol_down(self, i: discord.Interaction, _: discord.ui.Button):
        await self.cog._btn_volume(i, -0.1)

    @discord.ui.button(label="⏮️ من البداية", style=discord.ButtonStyle.secondary, row=2)
    async def restart(self, i: discord.Interaction, _: discord.ui.Button):
        await self.cog._btn_seek(i, absolute=0.0)

    @discord.ui.button(label="⏪ -10s", style=discord.ButtonStyle.secondary, row=2)
    async def back10(self, i: discord.Interaction, _: discord.ui.Button):
        await self.cog._btn_seek(i, relative=-10.0)

    @discord.ui.button(label="⏩ +10s", style=discord.ButtonStyle.secondary, row=2)
    async def fwd10(self, i: discord.Interaction, _: discord.ui.Button):
        await self.cog._btn_seek(i, relative=+10.0)


class AddToQueueModal(discord.ui.Modal, title="Add to Queue"):
    query = discord.ui.TextInput(
        label="YouTube URL أو كلمات بحث",
        placeholder="مثال: Alan Walker Faded",
        required=True,
    )
    def __init__(self, cog: "MusicCog", guild_id: int, announce_channel_id: Optional[int]):
        super().__init__()
        self.cog = cog
        self.guild_id = guild_id
        self.announce_channel_id = announce_channel_id

    async def on_submit(self, i: discord.Interaction):
        await safe_defer(i, ephemeral=True)
        await self.cog._add_and_maybe_play(i, str(self.query), override_channel_id=self.announce_channel_id)

# ---------- الكوغ ----------
class MusicCog(commands.Cog):
    """
    أوامر:
    /music_join    — يدخل الروم الصوتي
    /music_leave   — يخرج + يمسح الطابور ويوقف أي إعادة اتصال
    /music_play q  — تشغيل/إضافة
    /music_queue   — عرض الطابور
    /music_stop    — إيقاف ومسح
    /music_skip    — تخطي

    تحكم بالأزرار + زرّ إضافة.
    """
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.queues: dict[int, Deque[tuple[str, str, str]]] = {}    # guild_id -> deque[(title, page_url, stream_url)]
        self.volumes: dict[int, float] = {}                         # guild_id -> volume
        self.now_msgs: dict[int, discord.Message] = {}              # guild_id -> last NP msg
        self.announce_channels: dict[int, int] = {}                 # guild_id -> channel_id
        self.stream_cache: dict[str, str] = {}                      # page_url -> stream_url (cache)

        # تتبع وقت البدء و offset للseek
        self.play_start_ts: dict[int, float] = {}                   # guild_id -> time.time() عند بداية التشغيل
        self.seek_offset: dict[int, float] = {}                     # guild_id -> ثواني مطبّقة على ffmpeg -ss
        self.stop_flags: dict[int, bool] = {}                       # guild_id -> لمنع أي إعادة تشغيل بعد leave

    # ========== Helpers ==========
    def _get_q(self, gid: int) -> Deque[tuple[str, str, str]]:
        return self.queues.setdefault(gid, deque())

    def _get_vol(self, gid: int) -> float:
        return max(0.0, min(2.0, self.volumes.get(gid, 0.8)))

    def _set_vol(self, gid: int, v: float):
        self.volumes[gid] = max(0.0, min(2.0, v))

    def _elapsed(self, gid: int) -> float:
        """الزمن المشغّل الحالي (تقريبي)."""
        start = self.play_start_ts.get(gid, time.time())
        return max(0.0, time.time() - start)

    def _current_offset(self, gid: int) -> float:
        """الـoffset الحالي المطبّق على ffmpeg + الزمن المنقضي."""
        base = self.seek_offset.get(gid, 0.0)
        return max(0.0, base + self._elapsed(gid))

    async def _ensure_voice(self, i: discord.Interaction) -> Optional[discord.VoiceClient]:
        g = i.guild
        m = i.user if isinstance(i.user, discord.Member) else None
        if not m or not m.voice or not m.voice.channel:
            await safe_send(i, "⚠️ ادخل روم صوتي أولاً.", ephemeral=True)
            return None
        target = m.voice.channel
        vc = g.voice_client
        try:
            if vc and vc.is_connected():
                if vc.channel != target:
                    await vc.move_to(target)
                return vc
            return await asyncio.wait_for(target.connect(timeout=10), timeout=12)
        except Exception as e:
            await safe_send(i, f"❌ فشل الاتصال بالصوت: {e}", ephemeral=True)
            return None

    async def _yt_info(self, query: str) -> Optional[dict]:
        def _search():
            with yt_dlp.YoutubeDL(YTDLP_OPTS) as ydl:
                info = ydl.extract_info(query, download=False)
                if 'entries' in info:
                    info = info['entries'][0]
                return {
                    "title": info.get("title"),
                    "webpage_url": info.get("webpage_url"),
                    "url": info.get("url"),  # أحيانًا يكون stream مباشر
                }
        return await asyncio.to_thread(_search)

    def _extract_stream(self, page_url: str) -> str:
        if page_url in self.stream_cache:
            return self.stream_cache[page_url]
        with yt_dlp.YoutubeDL(YTDLP_OPTS) as ydl:
            info = ydl.extract_info(page_url, download=False)
            url = info["url"]
            self.stream_cache[page_url] = url
            return url

    async def _send_now_playing(self, channel: discord.abc.Messageable, title: str, url: str, gid: int):
        emb = discord.Embed(title="Now Playing", description=f"**{title}**\n<{url}>", color=discord.Color.green())
        view = MusicControls(self, gid, getattr(channel, "id", None))
        try:
            prev = self.now_msgs.get(gid)
            if prev:
                try:
                    await prev.delete()
                except Exception:
                    pass
            msg = await channel.send(embed=emb, view=view)
            self.now_msgs[gid] = msg
        except Exception:
            pass

    def _play_source(self, gid: int, stream_url: str, *, seek_sec: float = 0.0) -> discord.AudioSource:
        before = FFMPEG_BEFORE
        if seek_sec > 0:
            before = f"-ss {seek_sec} {FFMPEG_BEFORE}"
        src = discord.FFmpegPCMAudio(
            stream_url,
            executable=FFMPEG_BIN,
            before_options=before,
            options="-vn",
        )
        vol = self._get_vol(gid)
        return discord.PCMVolumeTransformer(src, volume=vol)

    def _play_next(self, guild: discord.Guild):
        if self.stop_flags.get(guild.id):
            # تم طلب stop/leave — لا ترجع تشغّل
            return
        vc = guild.voice_client
        if not vc:
            return
        q = self._get_q(guild.id)
        if not q:
            # نظّف
            self.now_msgs.pop(guild.id, None)
            return

        title, page_url, stream_url = q[0]
        # إعادة ضبط المؤقّت والـoffset
        self.play_start_ts[guild.id] = time.time()
        # لاحظ: لما نبدأ مقطع جديد، نرجّع offset للصفر
        self.seek_offset[guild.id] = 0.0

        def after_play(err):
            if err:
                print("Music error:", err)
            if q:
                q.popleft()
            # شغّل التالي
            self._play_next(guild)

        try:
            src = self._play_source(guild.id, stream_url, seek_sec=0.0)
            vc.play(src, after=after_play)
            # أرسل لوحة الآن
            try:
                ch_id = self.announce_channels.get(guild.id)
                ch = guild.get_channel(ch_id) if ch_id else (guild.system_channel or (guild.text_channels[0] if guild.text_channels else None))
                if ch:
                    asyncio.create_task(self._send_now_playing(ch, title, page_url, guild.id))
            except Exception:
                pass
        except Exception as e:
            print("FFmpeg play error:", e)
            if q:
                q.popleft()
            self._play_next(guild)

    async def _seek_and_resume(self, i: discord.Interaction, *, absolute: Optional[float] = None, relative: Optional[float] = None):
        """إعادة إنشاء المصدر مع -ss."""
        g = i.guild
        vc = g.voice_client if g else None
        if not vc or (not vc.is_playing() and not vc.is_paused()):
            return await safe_send(i, "⚠️ لا يوجد تشغيل حالي.", ephemeral=True)

        q = self._get_q(g.id)
        if not q:
            return await safe_send(i, "⚠️ لا يوجد مقطع في الطابور.", ephemeral=True)

        # العنصر الحالي هو أول عنصر بالطابور
        title, page_url, stream_url = q[0]

        # الوقت الحالي
        cur = self._current_offset(g.id)
        if absolute is not None:
            new_off = max(0.0, absolute)
        else:
            new_off = max(0.0, cur + (relative or 0.0))

        # حدّث seek_offset ووقت البداية (رح يبدأ من جديد)
        self.seek_offset[g.id] = new_off
        self.play_start_ts[g.id] = time.time()

        try:
            was_paused = vc.is_paused()
            vc.stop()  # يوقف المصدر الحالي ثم after() رح يشغل التالي… لذلك نمنع هذا بس نعيد تشغيل نفس المقطع فورًا
        except Exception:
            pass

        # لإبقاء نفس العنصر “حالي”، نرجّع العنصر إلى بداية الطابور إن كان انشال بالغلط
        if not q or q[0][1] != page_url:
            q.appendleft((title, page_url, stream_url))

        try:
            new_src = self._play_source(g.id, stream_url, seek_sec=new_off)
            vc.play(new_src)
            if was_paused:
                vc.pause()
            await safe_send(i, f"⏱️ Seek إلى **{int(new_off)}s**", ephemeral=True)
        except Exception as e:
            await safe_send(i, f"❌ فشل الـseek: {e}", ephemeral=True)

    async def _add_and_maybe_play(self, i: discord.Interaction, query: str, *, override_channel_id: Optional[int] = None):
        vc = await self._ensure_voice(i)
        if not vc:
            return

        info = await self._yt_info(query)
        if not info:
            return await safe_send(i, "❌ لم أجد نتيجة.", ephemeral=True)

        page_url = info["webpage_url"] or info["url"]
        # استخرج stream (مع كاش)
        stream_url = await asyncio.to_thread(self._extract_stream, page_url)

        q = self._get_q(i.guild_id)
        q.append((info["title"], page_url, stream_url))

        # خزّن قناة العرض
        ch = i.channel
        if override_channel_id:
            self.announce_channels[i.guild_id] = override_channel_id
        elif hasattr(ch, "id"):
            self.announce_channels[i.guild_id] = ch.id

        # إلغاء أي منع تشغيل سابق
        self.stop_flags[i.guild_id] = False

        if not vc.is_playing() and not vc.is_paused():
            self._play_next(i.guild)
            await safe_send(i, f"▶️ تشغيل الآن: **{info['title']}**", ephemeral=False)
        else:
            await safe_send(i, f"➕ أُضيفت للقائمة: **{info['title']}**", ephemeral=False)

    # ========== أزرار ==========
    async def _btn_play_pause(self, i: discord.Interaction):
        vc = i.guild.voice_client if i.guild else None
        if not vc:
            return await safe_send(i, "⚠️ غير متصل.", ephemeral=True)
        if vc.is_playing():
            vc.pause()
            return await safe_send(i, "⏸️ إيقاف مؤقت.", ephemeral=True)
        if vc.is_paused():
            vc.resume()
            return await safe_send(i, "▶️ استئناف.", ephemeral=True)
        return await safe_send(i, "ℹ️ لا يوجد تشغيل حاليًا.", ephemeral=True)

    async def _btn_skip(self, i: discord.Interaction):
        vc = i.guild.voice_client if i.guild else None
        if not vc or not vc.is_playing():
            return await safe_send(i, "⚠️ لا يوجد شيء يُشغَّل.", ephemeral=True)
        vc.stop()
        await safe_send(i, "⏭️ تخطي.", ephemeral=True)

    async def _btn_stop(self, i: discord.Interaction):
        gid = i.guild_id
        vc = i.guild.voice_client if i.guild else None
        self.stop_flags[gid] = True
        self._get_q(gid).clear()
        if vc and (vc.is_playing() or vc.is_paused()):
            vc.stop()
        await safe_send(i, "⏹️ تم الإيقاف ومسح القائمة.", ephemeral=True)

    async def _btn_volume(self, i: discord.Interaction, delta: float):
        gid = i.guild_id
        vc = i.guild.voice_client if i.guild else None
        if not vc or not vc.source:
            return await safe_send(i, "⚠️ لا يوجد مصدر صوت حالي.", ephemeral=True)
        self._set_vol(gid, self._get_vol(gid) + delta)
        try:
            if isinstance(vc.source, discord.PCMVolumeTransformer):
                vc.source.volume = self._get_vol(gid)
        except Exception:
            pass
        pct = int(self._get_vol(gid) * 100)
        await safe_send(i, f"🔈 الصوت: **{pct}%**", ephemeral=True)

    async def _btn_seek(self, i: discord.Interaction, *, absolute: Optional[float] = None, relative: Optional[float] = None):
        await self._seek_and_resume(i, absolute=absolute, relative=relative)

    # ========== Slash ==========
    @app_commands.command(name="music_join", description="يدخل الروم الصوتي")
    async def music_join(self, i: discord.Interaction):
        await safe_defer(i, ephemeral=True)
        vc = await self._ensure_voice(i)
        if vc:
            await safe_send(i, f"✅ دخلت: **{vc.channel.name}**", ephemeral=True)

    @app_commands.command(name="music_leave", description="يخرج من الروم الصوتي (ويمسح الطابور)")
    async def music_leave(self, i: discord.Interaction):
        await safe_defer(i, ephemeral=True)
        gid = i.guild_id
        self.stop_flags[gid] = True  # امنع أي تشغيل لاحق
        q = self._get_q(gid)
        q.clear()
        self.now_msgs.pop(gid, None)
        self.announce_channels.pop(gid, None)
        self.play_start_ts.pop(gid, None)
        self.seek_offset.pop(gid, None)

        vc = i.guild.voice_client if i.guild else None
        if vc:
            try:
                if vc.is_playing() or vc.is_paused():
                    vc.stop()
            except Exception:
                pass
            try:
                await vc.disconnect(force=True)
            except Exception:
                pass
            await safe_send(i, "👋 خرجت من الروم ومسحت الطابور.", ephemeral=True)
        else:
            await safe_send(i, "⚠️ لستُ متصلاً.", ephemeral=True)

    @app_commands.command(name="music_play", description="تشغيل أغنية (رابط أو كلمات بحث)")
    @app_commands.describe(query="YouTube URL أو كلمات للبحث")
    async def music_play(self, i: discord.Interaction, query: str):
        await safe_defer(i, ephemeral=False)
        await self._add_and_maybe_play(i, query)

    @app_commands.command(name="music_queue", description="عرض قائمة الانتظار الحالية")
    async def music_queue(self, i: discord.Interaction):
        q = list(self._get_q(i.guild_id))
        if not q:
            return await safe_send(i, "القائمة فارغة.", ephemeral=True)
        lines = [f"**{idx+1}.** {t} (<{u}>)" for idx, (t, u, _) in enumerate(q)]
        await safe_send(i, "\n".join(lines[:20]), ephemeral=False)

    @app_commands.command(name="music_stop", description="إيقاف التشغيل ومسح الطابور")
    async def music_stop(self, i: discord.Interaction):
        await safe_defer(i, ephemeral=True)
        await self._btn_stop(i)

    @app_commands.command(name="music_skip", description="تخطي المقطع الحالي")
    async def music_skip(self, i: discord.Interaction):
        await safe_defer(i, ephemeral=True)
        await self._btn_skip(i)

async def setup(bot: commands.Bot):
    await bot.add_cog(MusicCog(bot))