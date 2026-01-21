# cogs/roles.py
import discord
from discord import app_commands
from discord.ext import commands

# ==========================
# إعدادات الرتب (ضع IDs الصحيحة لديك)
# ==========================
CATEGORY_LIMITS = {
    "Gender": 1,
    "Region": 3,
    "Mode":   3,
    "Device": 2,
    "Color":  1,
}

# فئات + الرولز (label, role_id, emoji)
CATEGORIES = {
    "Gender": [
        ("Male | ذكر",   1425376853878898728, "♂️"),
        ("Female | أنثى", 1425376909470208040, "♀️"),
    ],
    "Region": [
        ("EU | أوروبا",      1425376933302243380, "🇪🇺"),
        ("Africa | أفريقيا",  1425378022382637146, "🌍"),
        ("Asia | آسيا",      1425376985038983228, "🌏"),
        ("NA | أمريكا الشمالية", 1425377004328325204, "🇺🇸"),
        ("LATAM | أمريكا اللاتينية",   1425377030924533790, "🇧🇷"),
        ("MENA | الشرق الأوسط وشمال أفريقيا",    1425376957930930237, "🧭"),
        ("Garena",  1425377064684617759, "🎮"),
    ],
    "Mode": [
        ("Multiplayer | متعدد اللاعبين",   1425377097592995883, "🎯"),
        ("Battle Royale | باتل رويال", 1425377180874965112, "🪖"),
        ("Zombies | زومبي",       1425377227259777035, "🧟"),
    ],
    "Device": [
        ("Phone | هاتف",    1425377257287057480, "📱"),
        ("Tablet | تابلت",   1425377276589117470, "📟"),
        ("Emulator | محاكي", 1425377322600632340, "🖥️"),
    ],
}

# ألوان: label -> (role_id, emoji مربع ملون)
color_roles = {
    "Red | أحمر":    (1425377490775310437, "🟥"),
    "Blue | أزرق":   (1425377568995020880, "🟦"),
    "Green | أخضر":  (1425377522228531281, "🟩"),
    "Purple | بنفسجي": (1425377541845160047, "🟪"),
}

TAB_ORDER = ["Gender", "Region", "Mode", "Device", "Color"]

# ==========================
# أدوات بناء الـ embed
# ==========================
def _top_image_for(guild: discord.Guild, banner_url: str | None) -> str | None:
    if banner_url:
        return banner_url
    if guild and guild.banner:
        return guild.banner.url
    if guild and guild.icon:
        return guild.icon.url
    return None

def _boxed_embed(guild: discord.Guild, banner_url: str | None, title: str, subtitle: str) -> discord.Embed:
    name = guild.name if guild else "Server"
    e = discord.Embed(
        title=f"🔥 {name} — ROLES | الرُتب",
        description=(
            "```ansi\n"
            "\u001b[38;2;255;106;0m"
            f"{title}\n"
            "────────────────────────────────────\n"
            "\u001b[0m"
            f"{subtitle}\n"
            "```"
            "✅ اختر من القائمة أدناه | Choose from the dropdown"
        ),
        color=discord.Color.from_str("#ff6a00"),
    )
    top = _top_image_for(guild, banner_url)
    if top:
        e.set_image(url=top)
    if guild and guild.icon:
        e.set_author(name=name, icon_url=guild.icon.url)
    return e

# ==========================
# الـ UI
# ==========================
class CategorySelect(discord.ui.Select):
    def __init__(self, category: str):
        self.category = category
        if category == "Color":
            options_data = [(label, rid, emoji) for label, (rid, emoji) in color_roles.items()]
        else:
            options_data = CATEGORIES[category]

        max_vals = CATEGORY_LIMITS.get(category, 1)
        opts: list[discord.SelectOption] = []
        for label, role_id, emoji in options_data:
            opts.append(discord.SelectOption(label=label, value=str(role_id), emoji=emoji or None))

        placeholder = {
            "Gender": "Gender | الجنس",
            "Region": "Region | المنطقة",
            "Mode":   "Mode | المود",
            "Device": "Device | الجهاز",
            "Color":  "Color | اللون",
        }.get(category, category)

        super().__init__(placeholder=placeholder, min_values=0, max_values=max_vals, options=opts, row=1)

    async def callback(self, interaction: discord.Interaction):
        try:
            await interaction.response.defer(ephemeral=True, thinking=False)
        except discord.InteractionResponded:
            pass

        if not isinstance(interaction.user, discord.Member):
            return await interaction.followup.send("⚠️ استخدم اللوحة داخل السيرفر | Use this panel inside the server.", ephemeral=True)

        member: discord.Member = interaction.user
        guild: discord.Guild = member.guild
        me = guild.me

        if self.category == "Color":
            options_data = [(label, rid, emoji) for label, (rid, emoji) in color_roles.items()]
        else:
            options_data = CATEGORIES[self.category]
        cat_roles = [guild.get_role(rid) for (_, rid, _) in options_data if guild.get_role(rid)]

        chosen_ids = set(int(v) for v in (self.values or []))
        chosen_roles = [guild.get_role(rid) for rid in chosen_ids if guild.get_role(rid)]
        current_in_cat = [r for r in member.roles if r in cat_roles]

        if not me.guild_permissions.manage_roles:
            return await interaction.followup.send("🚫 ناقصة صلاحية **Manage Roles** | Missing Manage Roles permission.", ephemeral=True)
        unmanageable = [r for r in (current_in_cat + chosen_roles) if not (r < me.top_role)]
        if unmanageable:
            names = ", ".join(r.name for r in unmanageable)
            return await interaction.followup.send(f"🚫 رتبة البوت تحت: **{names} | Bot role is below**", ephemeral=True)

        to_remove = [r for r in current_in_cat if r.id not in chosen_ids]
        to_add = [r for r in chosen_roles if r not in current_in_cat]

        try:
            if to_remove:
                await member.remove_roles(*to_remove, reason=f"SelfRoles Tabs: clear {self.category}")
            if to_add:
                await member.add_roles(*to_add, reason=f"SelfRoles Tabs: select {self.category}")
        except discord.Forbidden:
            return await interaction.followup.send("🚫 لا أستطيع تعديل هذه الرتب | Cannot manage these roles.", ephemeral=True)

        if chosen_roles:
            names = ", ".join(r.name for r in chosen_roles)
            await interaction.followup.send(f"✅ تم اختيار: **{names} | Selected roles**", ephemeral=True)
        else:
            await interaction.followup.send("🧹 تمت إزالة اختيارك | Your selection cleared", ephemeral=True)

class TabButton(discord.ui.Button):
    def __init__(self, tab_name: str, active: bool):
        style = discord.ButtonStyle.primary if active else discord.ButtonStyle.secondary
        super().__init__(label=tab_name, style=style, row=0)
        self.tab_name = tab_name

    async def callback(self, interaction: discord.Interaction):
        view: "TabsView" = self.view  # type: ignore
        view.rebuild(self.tab_name)
        try:
            await interaction.response.edit_message(embed=view.embed(), view=view)
        except discord.InteractionResponded:
            await interaction.message.edit(embed=view.embed(), view=view)

class TabsView(discord.ui.View):
    def __init__(self, guild: discord.Guild, banner_url: str | None, start_tab: str = "Gender"):
        super().__init__(timeout=None)
        self.guild = guild
        self.banner_url = banner_url
        self.current_tab = start_tab
        for name in TAB_ORDER:
            self.add_item(TabButton(name, active=(name == self.current_tab)))
        self.add_item(CategorySelect(self.current_tab))

    def rebuild(self, new_tab: str):
        self.current_tab = new_tab
        self.clear_items()
        for name in TAB_ORDER:
            self.add_item(TabButton(name, active=(name == self.current_tab)))
        self.add_item(CategorySelect(self.current_tab))

    def embed(self) -> discord.Embed:
        titles = {
            "Gender": "الجنس • Gender",
            "Region": "المنطقة • Region",
            "Mode":   "المود • Mode",
            "Device": "الجهاز • Device",
            "Color":  "الألوان • Color",
        }
        subs = {
            "Gender": "اختر جنسًا واحدًا | Choose one gender.",
            "Region": "يمكنك اختيار حتى 3 مناطق | Up to 3 regions.",
            "Mode":   "يمكنك اختيار حتى 3 أنماط لعب | Up to 3 game modes.",
            "Device": "يمكنك اختيار حتى جهازين | Up to 2 devices.",
            "Color":  "اختر لونًا واحدًا لاسمك | Choose one color.",
        }
        return _boxed_embed(self.guild, self.banner_url, titles[self.current_tab], subs[self.current_tab])

# ==========================
# الـ Cog + أمر الإرسال
# ==========================
class RolesTabsCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="roles_panel_tabs", description="لوحة رتب بنظام تبويبات بإطار واحد | Tabs roles panel")
    @app_commands.describe(channel="القناة التي نضع فيها اللوحة | Channel to send panel", banner_url="رابط بانر اختياري | Optional banner URL")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def roles_panel_tabs(self, interaction: discord.Interaction, channel: discord.TextChannel, banner_url: str | None = None):
        view = TabsView(interaction.guild, banner_url, start_tab="Gender")
        await channel.send(embed=view.embed(), view=view)
        await interaction.response.send_message(f"✅ تم إنشاء لوحة الرتب (تبويبات) في {channel.mention} | Roles panel created in {channel.mention}", ephemeral=True)

async def setup(bot: commands.Bot):
    if not bot.get_cog("RolesTabsCog"):
        await bot.add_cog(RolesTabsCog(bot))
