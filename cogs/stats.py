# cogs/server_stats.py
import discord
from discord.ext import commands, tasks
from discord import app_commands

class ServerStats(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.stats_messages = {}  # لتخزين الرسائل التي تعرض الإحصائيات

    @app_commands.command(
        name="server_stats",
        description="عرض إحصائيات السيرفر الحالية بالعربي والإنجليزي"
    )
    @app_commands.describe(channel="القناة التي تريد إرسال الإحصائيات فيها")
    @app_commands.checks.has_permissions(administrator=True)
    async def server_stats(self, interaction: discord.Interaction, channel: discord.TextChannel):
        guild = interaction.guild
        embed = self.build_embed(guild)
        msg = await channel.send(embed=embed)
        self.stats_messages[guild.id] = msg.id  # حفظ الرسالة لتحديثها لاحقًا
        await interaction.response.send_message(f"✅ تم إرسال إحصائيات السيرفر في {channel.mention}", ephemeral=True)

    def build_embed(self, guild: discord.Guild) -> discord.Embed:
        members = guild.members
        humans = sum(1 for m in members if not m.bot)
        bots = sum(1 for m in members if m.bot)
        total_channels = len(guild.channels)
        text_channels = len(guild.text_channels)
        voice_channels = len(guild.voice_channels)
        roles_count = len(guild.roles)

        embed = discord.Embed(
            title=f"📊 Server Stats | إحصائيات السيرفر: {guild.name}",
            description=(
                f"👥 Total Members | الأعضاء: {len(members)}\n"
                f"🧑 Humans | البشر: {humans}\n"
                f"🤖 Bots | البوتات: {bots}\n"
                f"📄 Text Channels | القنوات النصية: {text_channels}\n"
                f"🔊 Voice Channels | القنوات الصوتية: {voice_channels}\n"
                f"🎨 Roles | الرتب: {roles_count}\n"
                f"💡 Total Channels | المجموع: {total_channels}"
            ),
            color=discord.Color.green()
        )
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        return embed

    @tasks.loop(minutes=5)
    async def auto_update_stats(self):
        # تحديث الرسائل المخزنة تلقائيًا كل 5 دقائق
        for guild_id, msg_id in self.stats_messages.items():
            guild = self.bot.get_guild(guild_id)
            if not guild:
                continue
            channel = guild.get_channel(msg_id)  # حاول نصل للرسالة بشكل مباشر
            if not channel:
                continue
            try:
                msg = await channel.fetch_message(msg_id)
                await msg.edit(embed=self.build_embed(guild))
            except Exception:
                continue

async def setup(bot: commands.Bot):
    if not bot.get_cog("ServerStats"):
        await bot.add_cog(ServerStats(bot))
