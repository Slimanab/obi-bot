import discord
from discord.ext import commands
from discord import app_commands
import sqlite3
import io

DB_PATH = "bot_data.db"

# ---------------- DATABASE ----------------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS guild_settings (
            guild_id INTEGER PRIMARY KEY,
            clan_category_id INTEGER,
            problem_category_id INTEGER,
            clan_panel_channel_id INTEGER,
            problem_panel_channel_id INTEGER,
            transcript_channel_id INTEGER,
            allowed_role_ids TEXT
        )
    """)
    conn.commit()
    conn.close()

def get_guild_settings(guild_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT clan_category_id, problem_category_id, clan_panel_channel_id,
               problem_panel_channel_id, transcript_channel_id, allowed_role_ids
        FROM guild_settings
        WHERE guild_id = ?
    """, (guild_id,))
    result = c.fetchone()
    conn.close()
    return result

def set_guild_settings(guild_id, clan_category, problem_category, clan_panel_channel,
                       problem_panel_channel, transcript_channel, allowed_roles_ids):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        REPLACE INTO guild_settings (guild_id, clan_category_id, problem_category_id,
                                     clan_panel_channel_id, problem_panel_channel_id, transcript_channel_id,
                                     allowed_role_ids)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (guild_id, clan_category, problem_category, clan_panel_channel,
          problem_panel_channel, transcript_channel, allowed_roles_ids))
    conn.commit()
    conn.close()

# ---------------- TRANSCRIPT ----------------
async def create_transcript(channel: discord.TextChannel):
    messages = []
    async for msg in channel.history(limit=None, oldest_first=True):
        messages.append(f"[{msg.created_at}] {msg.author}: {msg.content}")
    return discord.File(io.BytesIO("\n".join(messages).encode("utf-8")), filename=f"{channel.name}.txt")

# ---------------- TICKET CONTROLS ----------------
class TicketControlView(discord.ui.View):
    def __init__(self, allowed_roles):
        super().__init__(timeout=None)
        self.allowed_roles = allowed_roles

    @discord.ui.button(label="Close Ticket", style=discord.ButtonStyle.danger, emoji="🔒")
    async def close(self, interaction: discord.Interaction, button: discord.ui.Button):
        member = interaction.user
        if not (member.guild_permissions.administrator or any(r in self.allowed_roles for r in member.roles)):
            return await interaction.response.send_message("❌ Only allowed roles or Admins can close tickets.", ephemeral=True)

        settings = get_guild_settings(interaction.guild.id)
        if not settings or not settings[4]:
            return await interaction.response.send_message("⚠️ Transcript channel not set.", ephemeral=True)

        transcript_channel = interaction.guild.get_channel(settings[4])
        transcript = await create_transcript(interaction.channel)
        await transcript_channel.send(f"📄 Transcript from {interaction.channel.name}", file=transcript)
        await interaction.channel.delete()

# ---------------- MODALS ----------------
class ClanApplyModal(discord.ui.Modal, title="🏰 Clan Application"):
    rank = discord.ui.TextInput(label="Rank", required=True)
    level = discord.ui.TextInput(label="Level", required=True)
    uid = discord.ui.TextInput(label="UID", required=True)

    async def on_submit(self, interaction: discord.Interaction):
        settings = get_guild_settings(interaction.guild.id)
        if not settings or not settings[0]:
            return await interaction.response.send_message("⚠️ Please run `/setup_guild` first.", ephemeral=True)

        allowed_roles = [interaction.guild.get_role(int(r)) for r in settings[5].split(",") if interaction.guild.get_role(int(r))]
        category = interaction.guild.get_channel(settings[0])

        overwrites = {interaction.guild.default_role: discord.PermissionOverwrite(read_messages=False),
                      interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True)}
        for role in allowed_roles:
            overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        channel = await interaction.guild.create_text_channel(
            name=f"clan-{interaction.user.name}",
            category=category,
            overwrites=overwrites
        )
        await channel.send(
            f"🏰 **Clan Application**\n👤 {interaction.user.mention}\n**Rank:** {self.rank.value}\n**Level:** {self.level.value}\n**UID:** {self.uid.value}",
            view=TicketControlView(allowed_roles)
        )
        await interaction.response.send_message("✅ Clan ticket opened.", ephemeral=True)

class ProblemModal(discord.ui.Modal, title="⚠️ Problem Ticket"):
    problem = discord.ui.TextInput(label="Describe your problem", style=discord.TextStyle.paragraph, required=True)

    async def on_submit(self, interaction: discord.Interaction):
        settings = get_guild_settings(interaction.guild.id)
        if not settings or not settings[1]:
            return await interaction.response.send_message("⚠️ Please run `/setup_guild` first.", ephemeral=True)

        allowed_roles = [interaction.guild.get_role(int(r)) for r in settings[5].split(",") if interaction.guild.get_role(int(r))]
        category = interaction.guild.get_channel(settings[1])

        overwrites = {interaction.guild.default_role: discord.PermissionOverwrite(read_messages=False),
                      interaction.user: discord.PermissionOverwrite(read_messages=True, send_messages=True)}
        for role in allowed_roles:
            overwrites[role] = discord.PermissionOverwrite(read_messages=True, send_messages=True)

        channel = await interaction.guild.create_text_channel(
            name=f"problem-{interaction.user.name}",
            category=category,
            overwrites=overwrites
        )
        await channel.send(
            f"⚠️ **Problem Ticket**\n👤 {interaction.user.mention}\n📝 {self.problem.value}",
            view=TicketControlView(allowed_roles)
        )
        await interaction.response.send_message("✅ Problem ticket opened.", ephemeral=True)

# ---------------- PANELS ----------------
class ClanPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Apply to Clan", style=discord.ButtonStyle.success, emoji="🏰")
    async def clan(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ClanApplyModal())

class ProblemPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Contact Staff", style=discord.ButtonStyle.danger, emoji="⚠️")
    async def problem(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ProblemModal())

# ---------------- COGS ----------------
class Tickets(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        init_db()

    @app_commands.command(name="send_panels", description="Send Clan and Problem panels")
    @app_commands.checks.has_permissions(administrator=True)
    async def send_panels(self, interaction: discord.Interaction):
        settings = get_guild_settings(interaction.guild.id)
        if not settings:
            return await interaction.response.send_message("⚠️ Please run `/setup_guild` first.", ephemeral=True)

        clan_channel = interaction.guild.get_channel(settings[2])
        problem_channel = interaction.guild.get_channel(settings[3])

        clan_embed = discord.Embed(title="🏰 Clan Apply", description="Click below to apply for a clan.", color=discord.Color.green())
        clan_embed.set_image(url=interaction.guild.icon.url)
        problem_embed = discord.Embed(title="⚠️ Contact Staff", description="Click below to contact staff.", color=discord.Color.red())
        problem_embed.set_image(url=interaction.guild.icon.url)

        await clan_channel.send(embed=clan_embed, view=ClanPanelView())
        await problem_channel.send(embed=problem_embed, view=ProblemPanelView())
        await interaction.response.send_message("✅ Panels sent successfully.", ephemeral=True)

class SetupGuild(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        init_db()

    @app_commands.command(
        name="setup_guild",
        description="Setup categories, panels, transcript channel, and allowed roles"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def setup_guild(
        self,
        interaction: discord.Interaction,
        clan_category: discord.CategoryChannel,
        problem_category: discord.CategoryChannel,
        clan_panel_channel: discord.TextChannel,
        problem_panel_channel: discord.TextChannel,
        transcript_channel: discord.TextChannel,
        allowed_roles: str  # IDs separated by comma
    ):
        set_guild_settings(
            interaction.guild.id,
            clan_category.id,
            problem_category.id,
            clan_panel_channel.id,
            problem_panel_channel.id,
            transcript_channel.id,
            allowed_roles
        )
        await interaction.response.send_message("✅ Guild settings saved.", ephemeral=True)

# ---------------- SETUP FUNCTION ----------------
async def setup(bot):
    await bot.add_cog(Tickets(bot))
    await bot.add_cog(SetupGuild(bot))
