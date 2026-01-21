# cogs/members.py
import discord
from discord.ext import commands
from discord import app_commands

class Members(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ---------------- WHOIS ----------------
    @app_commands.command(
        name="whois",
        description="Get information about a member by UID"
    )
    @app_commands.describe(uid="UID of the member")
    async def whois(self, interaction: discord.Interaction, uid: str):
        guild = interaction.guild
        member = guild.get_member(int(uid))
        if not member:
            return await interaction.response.send_message(f"❌ Member with UID `{uid}` not found.", ephemeral=True)
        
        embed = discord.Embed(
            title=f"👤 Whois: {member}",
            color=discord.Color.blurple()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.add_field(name="ID", value=member.id, inline=True)
        embed.add_field(name="Display Name", value=member.display_name, inline=True)
        embed.add_field(name="Bot?", value=member.bot, inline=True)
        embed.add_field(name="Joined At", value=member.joined_at.strftime("%Y-%m-%d %H:%M:%S"), inline=True)
        embed.add_field(name="Top Role", value=member.top_role.mention, inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    # ---------------- MODERATION ----------------
    async def _get_member(self, interaction: discord.Interaction, uid: str):
        member = interaction.guild.get_member(int(uid))
        if not member:
            await interaction.response.send_message(f"❌ Member with UID `{uid}` not found.", ephemeral=True)
        return member

    @app_commands.command(name="mute", description="Mute a member by giving them the Muted role")
    @app_commands.describe(uid="UID of the member", role="Role to use as Mute")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def mute(self, interaction: discord.Interaction, uid: str, role: discord.Role):
        member = await self._get_member(interaction, uid)
        if not member: return
        try:
            await member.add_roles(role, reason=f"Muted by {interaction.user}")
            await interaction.response.send_message(f"✅ {member.mention} muted with {role.mention}", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("🚫 I cannot add that role.", ephemeral=True)

    @app_commands.command(name="unmute", description="Remove the Mute role from a member")
    @app_commands.describe(uid="UID of the member", role="Role to remove")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def unmute(self, interaction: discord.Interaction, uid: str, role: discord.Role):
        member = await self._get_member(interaction, uid)
        if not member: return
        try:
            await member.remove_roles(role, reason=f"Unmuted by {interaction.user}")
            await interaction.response.send_message(f"✅ {member.mention} unmuted ({role.mention} removed)", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("🚫 I cannot remove that role.", ephemeral=True)

    @app_commands.command(name="kick", description="Kick a member from the server")
    @app_commands.describe(uid="UID of the member", reason="Reason for kick")
    @app_commands.checks.has_permissions(kick_members=True)
    async def kick(self, interaction: discord.Interaction, uid: str, reason: str = None):
        member = await self._get_member(interaction, uid)
        if not member: return
        try:
            await member.kick(reason=reason)
            await interaction.response.send_message(f"✅ {member.mention} kicked.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("🚫 I cannot kick this member.", ephemeral=True)

    @app_commands.command(name="ban", description="Ban a member from the server")
    @app_commands.describe(uid="UID of the member", reason="Reason for ban")
    @app_commands.checks.has_permissions(ban_members=True)
    async def ban(self, interaction: discord.Interaction, uid: str, reason: str = None):
        member = await self._get_member(interaction, uid)
        if not member: return
        try:
            await member.ban(reason=reason)
            await interaction.response.send_message(f"✅ {member.mention} banned.", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("🚫 I cannot ban this member.", ephemeral=True)

async def setup(bot: commands.Bot):
    if not bot.get_cog("Members"):
        await bot.add_cog(Members(bot))
