import discord
from discord.ext import commands
from discord import app_commands
import json
from pathlib import Path

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)
FILE = DATA_DIR / "socials.json"

ALLOWED_ROLE_ID = 1453141734161649807

PLATFORMS = {
    "instagram": ("Instagram", "https://instagram.com/"),
    "tiktok": ("TikTok", "https://www.tiktok.com/@"),
    "youtube": ("YouTube", "https://www.youtube.com/@"),
    "telegram": ("Telegram", "https://t.me/"),
    "twitter": ("Twitter", "https://twitter.com/"),
}

def load():
    if FILE.exists():
        return json.loads(FILE.read_text(encoding="utf-8"))
    return {}

def save(data):
    FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

def fix_url(base, value):
    value = value.strip()
    if value.startswith("http"):
        return value
    return base + value.lstrip("@")

def has_role(member: discord.Member):
    return any(r.id == ALLOWED_ROLE_ID for r in member.roles)

# ---------- MODAL ----------
class SocialModal(discord.ui.Modal, title="إضافة / تعديل حساباتك"):
    instagram = discord.ui.TextInput(label="Instagram", required=False)
    tiktok = discord.ui.TextInput(label="TikTok", required=False)
    youtube = discord.ui.TextInput(label="YouTube", required=False)
    telegram = discord.ui.TextInput(label="Telegram", required=False)
    twitter = discord.ui.TextInput(label="Twitter", required=False)

    async def on_submit(self, interaction: discord.Interaction):
        if not has_role(interaction.user):
            return await interaction.response.send_message(
                "❌ لا تملك الرول المطلوب لاستخدام هذه الخاصية",
                ephemeral=True
            )

        data = load()
        g = data.setdefault(str(interaction.guild_id), {})
        user = g.setdefault(str(interaction.user.id), {
            "name": interaction.user.display_name,
            "accounts": {}
        })

        user["name"] = interaction.user.display_name

        for key in PLATFORMS:
            val = getattr(self, key).value
            if val:
                user["accounts"][key] = fix_url(PLATFORMS[key][1], val)

        save(data)
        await update_panel(interaction.guild)
        await interaction.response.send_message("✅ تم حفظ حساباتك", ephemeral=True)

# ---------- SELECT ----------
class UserSelect(discord.ui.Select):
    def __init__(self, guild_data):
        options = [
            discord.SelectOption(label=v["name"], value=k)
            for k, v in guild_data.items()
        ] or [discord.SelectOption(label="لا يوجد أعضاء", value="none")]

        super().__init__(
            placeholder="اختر شخص لعرض حساباته",
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        uid = self.values[0]
        if uid == "none":
            return await interaction.response.send_message("لا بيانات", ephemeral=True)

        data = load()[str(interaction.guild_id)][uid]
        member = interaction.guild.get_member(int(uid))

        embed = discord.Embed(
            title=f"🌐 حسابات {data['name']}",
            color=discord.Color.blurple()
        )

        if member:
            embed.set_thumbnail(url=member.display_avatar.url)

        view = discord.ui.View()
        row = 0
        col = 0
        for key, url in data["accounts"].items():
            if col == 5:
                row += 1
                col = 0
            view.add_item(
                discord.ui.Button(
                    label=PLATFORMS[key][0],
                    url=url,
                    style=discord.ButtonStyle.link,
                    row=row
                )
            )
            col += 1

        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

# ---------- VIEW ----------
class PanelView(discord.ui.View):
    def __init__(self, guild_data):
        super().__init__(timeout=None)
        self.add_item(UserSelect(guild_data))
        self.add_item(AddButton())

class AddButton(discord.ui.Button):
    def __init__(self):
        super().__init__(
            label="➕ أضف / عدّل حساباتك",
            style=discord.ButtonStyle.success
        )

    async def callback(self, interaction: discord.Interaction):
        if not has_role(interaction.user):
            return await interaction.response.send_message(
                "❌ لا تملك الرول المطلوب لاستخدام هذه الخاصية",
                ephemeral=True
            )

        await interaction.response.send_modal(SocialModal())

# ---------- PANEL UPDATE ----------
PANEL_MESSAGE_ID = None

async def update_panel(guild: discord.Guild):
    global PANEL_MESSAGE_ID
    data = load().get(str(guild.id), {})

    embed = discord.Embed(
        title="📢 حسابات أعضاء السيرفر",
        description="اضغط ➕ لإضافة حساباتك\nأو اختر اسم لعرض حساباته",
        color=discord.Color.green()
    )

    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)

    view = PanelView(data)

    channel = discord.utils.get(guild.text_channels, name="socials")
    if not channel:
        return

    if PANEL_MESSAGE_ID:
        try:
            msg = await channel.fetch_message(PANEL_MESSAGE_ID)
            await msg.edit(embed=embed, view=view)
            return
        except:
            pass

    msg = await channel.send(embed=embed, view=view)
    PANEL_MESSAGE_ID = msg.id

# ---------- COG ----------
class Socials(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="socials_panel", description="إنشاء بانيل الحسابات")
    async def panel(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        await update_panel(interaction.guild)
        await interaction.followup.send("✅ تم إنشاء / تحديث البانيل")

async def setup(bot):
    await bot.add_cog(Socials(bot))
