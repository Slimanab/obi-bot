# cogs/kingdom.py
# ==========================================================
# 👑 Kingdom — Farms • Market • Alliances • Economy • Attack/Defense
# (Sliman edition — buttons, pagination, fixed harvest & stats)
# ==========================================================

from __future__ import annotations
import discord, asyncio, json, os, traceback, random, time, math, datetime
from typing import Optional, Dict, Any, List, Tuple
from discord import app_commands
from discord.ext import commands

# ---------------------------
# مسارات التخزين
# ---------------------------
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "..", "data")
os.makedirs(DATA_DIR, exist_ok=True)
STATE_PATH = os.path.join(DATA_DIR, "kingdom.json")

# ---------------------------
# وقت/مفاتيح مساعدة
# ---------------------------
def _now_ts() -> int:
    return int(time.time())

def _today_key() -> str:
    return datetime.datetime.utcnow().strftime("%Y-%m-%d")

# ---------------------------
# تحميل/حفظ + تأمين الحالة
# ---------------------------
_DEFAULT_STATE = {
    "players": {},                   # str(user_id) -> player dict
    "alliances": {},                 # name -> {"members":[str], "vault":int}
    "pending_alliance": {},          # str(target_id) -> {"from":int, "name":str}
    "market": {
        "base":  { "wheat": 12, "corn": 18, "rice": 22, "potato": 15, "tomato": 14 },
        "price": { "wheat": 12, "corn": 18, "rice": 22, "potato": 15, "tomato": 14 },
    },
    "crops_def": {                   # تعريف المحاصيل
        "wheat":  {"name": "قمح",   "grow_min": 5,  "sell": 10, "seed": 5},
        "corn":   {"name": "ذرة",   "grow_min": 8,  "sell": 16, "seed": 8},
        "rice":   {"name": "أرز",    "grow_min": 12, "sell": 22, "seed": 11},
        "potato": {"name": "بطاطا", "grow_min": 9,  "sell": 15, "seed": 7},
        "tomato": {"name": "طماطم", "grow_min": 7,  "sell": 13, "seed": 6},
    }
}

def _ensure_defaults(st: Dict[str, Any]) -> Dict[str, Any]:
    for k, v in _DEFAULT_STATE.items():
        if k not in st:
            st[k] = json.loads(json.dumps(v))
    st["market"].setdefault("base",  json.loads(json.dumps(_DEFAULT_STATE["market"]["base"])))
    st["market"].setdefault("price", json.loads(json.dumps(_DEFAULT_STATE["market"]["price"])))
    st.setdefault("crops_def", json.loads(json.dumps(_DEFAULT_STATE["crops_def"])))
    st.setdefault("players", {})
    # تأمين اللاعبين الحاليين بمفاتيح كاملة
    for suid, p in st["players"].items():
        p.setdefault("gold", 250)
        p.setdefault("inventory", {k: 0 for k in st["crops_def"].keys()})
        p.setdefault("planting", [])
        p.setdefault("defense", 0)
        p.setdefault("castle", 1)
        p.setdefault("alliance", None)
        p.setdefault("last_daily", "")
    return st

def _load_state() -> Dict[str, Any]:
    try:
        if os.path.exists(STATE_PATH):
            with open(STATE_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                return _ensure_defaults(data)
    except Exception:
        pass
    return _ensure_defaults(json.loads(json.dumps(_DEFAULT_STATE)))

def _save_state(st: Dict[str, Any]) -> None:
    try:
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

STATE = _load_state()

# ---------------------------
# نموذج اللاعب
# ---------------------------
def _player(uid: int) -> Dict[str, Any]:
    global STATE
    STATE = _ensure_defaults(STATE)
    s = str(uid)
    p = STATE["players"].get(s)
    if not p:
        p = {
            "gold": 250,
            "inventory": {k: 0 for k in STATE["crops_def"].keys()},
            "planting": [],
            "defense": 0,
            "castle": 1,
            "alliance": None,
            "last_daily": ""
        }
        STATE["players"][s] = p
        _save_state(STATE)
    else:
        # تأمين مفاتيح لاحقة
        p.setdefault("inventory", {k: 0 for k in STATE["crops_def"].keys()})
        # لو ضفنا محاصيل جديدة نضمن مفتاحها
        for cid in STATE["crops_def"].keys():
            p["inventory"].setdefault(cid, 0)
        p.setdefault("planting", [])
        p.setdefault("last_daily", "")
        p.setdefault("defense", 0)
        p.setdefault("castle", 1)
        p.setdefault("alliance", None)
        p.setdefault("gold", 0)
    return p

# ---------------------------
# أدوات رد آمن + View آمن
# ---------------------------
async def _safe_reply(interaction: discord.Interaction, content=None, embed=None, ephemeral=True):
    try:
        if not interaction.response.is_done():
            await interaction.response.send_message(content=content, embed=embed, ephemeral=ephemeral)
        else:
            await interaction.followup.send(content=content, embed=embed, ephemeral=ephemeral)
    except discord.NotFound:
        try:
            if content or embed:
                await interaction.channel.send(content or "", embed=embed)
        except Exception:
            pass
    except Exception:
        pass

class SafeView(discord.ui.View):
    def __init__(self, *, timeout: float | None = 600):
        super().__init__(timeout=timeout)

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item) -> None:
        try:
            traceback.print_exception(type(error), error, error.__traceback__)
        finally:
            await _safe_reply(interaction, f"❌ حصل خطأ: `{error}`", ephemeral=True)

# ==========================================================
# 🌾 الزراعة/الحصاد
# ==========================================================
def _crops_def() -> Dict[str, Any]:
    global STATE
    STATE = _ensure_defaults(STATE)
    return STATE["crops_def"]

def _market_price(cid: str) -> int:
    global STATE
    STATE = _ensure_defaults(STATE)
    base = STATE["market"]["base"].get(cid, _crops_def()[cid]["sell"])
    price = int(max(1, STATE["market"]["price"].get(cid, base)))
    return price

def _adjust_market(cid: str, delta_qty: int):
    """تعديل سعر السوق بحسب العرض/الطلب (مبسّط)."""
    global STATE
    STATE = _ensure_defaults(STATE)
    base = STATE["market"]["base"].get(cid, _crops_def()[cid]["sell"])
    price = STATE["market"]["price"].get(cid, base)
    price = price + int(math.copysign(max(1, abs(delta_qty)//5), -delta_qty))
    price = max(2, min(999, price))
    price = int((price * 9 + base) / 10)  # زحف نحو الأساسي
    STATE["market"]["price"][cid] = price
    _save_state(STATE)

def _format_time_left(ts_ready: int) -> str:
    left = ts_ready - _now_ts()
    if left <= 0:
        return "جاهز الآن"
    m, s = divmod(left, 60)
    return f"{m}m {s}s"

class PlantSelect(discord.ui.Select):
    def __init__(self, owner_id: int):
        self.owner_id = owner_id
        options = []
        for cid, meta in _crops_def().items():
            options.append(discord.SelectOption(
                label=f"{meta['name']} ({cid})",
                value=cid,
                description=f"زمن النمو ~ {meta['grow_min']} دقيقة — بذرة: {meta['seed']} ذهب"
            ))
        super().__init__(placeholder="اختر محصولًا للزراعة…", min_values=1, max_values=1, options=options, row=0)

    async def callback(self, interaction: discord.Interaction):
        try:
            await interaction.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        if interaction.user.id != self.owner_id:
            return await _safe_reply(interaction, "⚠️ هذه القائمة ليست لك.", ephemeral=True)

        cid = self.values[0]
        await _do_plant(interaction, self.owner_id, cid)

async def _do_plant(interaction: discord.Interaction, uid: int, cid: str):
    meta = _crops_def()[cid]
    pl = _player(uid)
    cost = meta["seed"]
    if pl["gold"] < cost:
        return await _safe_reply(interaction, f"💰 تحتاج **{cost}** ذهب. رصيدك: {pl['gold']}.", ephemeral=True)
    pl["gold"] -= cost
    ready_at = _now_ts() + int(meta["grow_min"] * 60)
    pl["planting"].append({"crop": cid, "ready_at": ready_at})
    _save_state(STATE)
    await _safe_reply(interaction, f"🌱 زرعت **{meta['name']}** — سيكون جاهزًا بعد **{meta['grow_min']}** دقيقة.", ephemeral=True)

class FarmingView(SafeView):
    def __init__(self, owner_id: int):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.add_item(PlantSelect(owner_id))

    async def _gate(self, i: discord.Interaction) -> bool:
        if i.user.id != self.owner_id:
            await _safe_reply(i, "⚠️ هذه اللوحة ليست لك.", ephemeral=True)
            return False
        return True

    # كبسات زرع سريعة
    @discord.ui.button(label="قمح 🌾", style=discord.ButtonStyle.success, row=1)
    async def plant_wheat(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        await _do_plant(i, self.owner_id, "wheat")

    @discord.ui.button(label="ذرة 🌽", style=discord.ButtonStyle.success, row=1)
    async def plant_corn(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        await _do_plant(i, self.owner_id, "corn")

    @discord.ui.button(label="أرز 🍚", style=discord.ButtonStyle.success, row=1)
    async def plant_rice(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        await _do_plant(i, self.owner_id, "rice")

    @discord.ui.button(label="بطاطا 🥔", style=discord.ButtonStyle.success, row=2)
    async def plant_potato(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        await _do_plant(i, self.owner_id, "potato")

    @discord.ui.button(label="طماطم 🍅", style=discord.ButtonStyle.success, row=2)
    async def plant_tomato(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        await _do_plant(i, self.owner_id, "tomato")

    @discord.ui.button(label="🧺 حصاد الجاهز", style=discord.ButtonStyle.primary, row=3)
    async def harvest_ready(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        pl = _player(self.owner_id)
        ready = [x for x in pl["planting"] if x["ready_at"] <= _now_ts()]
        if not ready:
            if pl["planting"]:
                texts = [f"• { _crops_def()[x['crop']]['name'] }: { _format_time_left(x['ready_at']) }"
                         for x in pl["planting"]]
                return await _safe_reply(i, "⏳ لم يجهز شيء بعد:\n" + "\n".join(texts), ephemeral=True)
            return await _safe_reply(i, "لا يوجد مزروعات حالياً.", ephemeral=True)

        total = 0
        for x in list(ready):
            pl["inventory"][x["crop"]] = pl["inventory"].get(x["crop"], 0) + 1
            pl["planting"].remove(x)
            total += 1
        _save_state(STATE)
        await _safe_reply(i, f"🧺 حصدت **{total}** وحدة (أُضيفت للمخزون).", ephemeral=True)

    @discord.ui.button(label="📦 مخزوني", style=discord.ButtonStyle.secondary, row=3)
    async def my_stock(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        pl = _player(self.owner_id)
        inv = pl["inventory"]
        desc = "\n".join([f"• { _crops_def()[k]['name'] }: **{v}**" for k, v in inv.items()]) or "لا شيء."
        await _safe_reply(i, f"📦 مخزونك:\n{desc}", ephemeral=True)

# ==========================================================
# 🛒 السوق (شراء/بيع)
# ==========================================================
class MarketSelect(discord.ui.Select):
    def __init__(self, owner_id: int):
        self.owner_id = owner_id
        opts = []
        for cid, meta in _crops_def().items():
            price = _market_price(cid)
            opts.append(discord.SelectOption(
                label=f"{meta['name']} ({cid})",
                value=cid,
                description=f"سعر السوق الحالي: {price} ذهب"
            ))
        super().__init__(placeholder="اختر سلعة…", min_values=1, max_values=1, options=opts, row=0)

    async def callback(self, interaction: discord.Interaction):
        try:
            await interaction.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        if interaction.user.id != self.owner_id:
            return await _safe_reply(interaction, "⚠️ هذه اللوحة ليست لك.", ephemeral=True)

        cid = self.values[0]
        price = _market_price(cid)
        await _safe_reply(interaction, f"🛒 **{_crops_def()[cid]['name']}** بسعر **{price}** ذهب/وحدة.\n"
                                       f"استخدم الأزرار: شراء/بيع (5 أو 10 أو 25).", ephemeral=True)

class MarketView(SafeView):
    def __init__(self, owner_id: int):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.add_item(MarketSelect(owner_id))

    async def _gate(self, i: discord.Interaction) -> bool:
        if i.user.id != self.owner_id:
            await _safe_reply(i, "⚠️ هذه اللوحة ليست لك.", ephemeral=True)
            return False
        return True

    def _current_selected(self) -> str | None:
        for ch in self.children:
            if isinstance(ch, MarketSelect) and ch.values:
                return ch.values[0]
        return None

    @discord.ui.button(label="🛍️ شراء ×5", style=discord.ButtonStyle.success, row=1)
    async def buy5(self, i: discord.Interaction, b: discord.ui.Button):
        await self._buy(i, 5)

    @discord.ui.button(label="🛍️ شراء ×10", style=discord.ButtonStyle.success, row=1)
    async def buy10(self, i: discord.Interaction, b: discord.ui.Button):
        await self._buy(i, 10)

    @discord.ui.button(label="🛍️ شراء ×25", style=discord.ButtonStyle.success, row=1)
    async def buy25(self, i: discord.Interaction, b: discord.ui.Button):
        await self._buy(i, 25)

    @discord.ui.button(label="💱 بيع ×5", style=discord.ButtonStyle.secondary, row=2)
    async def sell5(self, i: discord.Interaction, b: discord.ui.Button):
        await self._sell(i, 5)

    @discord.ui.button(label="💱 بيع ×10", style=discord.ButtonStyle.secondary, row=2)
    async def sell10(self, i: discord.Interaction, b: discord.ui.Button):
        await self._sell(i, 10)

    @discord.ui.button(label="💱 بيع ×25", style=discord.ButtonStyle.secondary, row=2)
    async def sell25(self, i: discord.Interaction, b: discord.ui.Button):
        await self._sell(i, 25)

    async def _buy(self, i: discord.Interaction, qty: int):
        try:
            await i.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        if not await self._gate(i): return
        cid = self._current_selected()
        if not cid:
            return await _safe_reply(i, "اختر سلعة أولًا من القائمة.", ephemeral=True)
        price = _market_price(cid)
        total = price * qty
        pl = _player(self.owner_id)
        if pl["gold"] < total:
            return await _safe_reply(i, f"💰 تحتاج **{total}** ذهب. رصيدك: {pl['gold']}.", ephemeral=True)
        pl["gold"] -= total
        pl["inventory"][cid] = pl["inventory"].get(cid, 0) + qty
        _adjust_market(cid, +qty)
        _save_state(STATE)
        await _safe_reply(i, f"✅ اشتريت {qty} × **{_crops_def()[cid]['name']}** بسعر {price}/وحدة. رصيدك الآن: {pl['gold']}.", ephemeral=True)

    async def _sell(self, i: discord.Interaction, qty: int):
        try:
            await i.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        if not await self._gate(i): return
        cid = self._current_selected()
        if not cid:
            return await _safe_reply(i, "اختر سلعة أولًا من القائمة.", ephemeral=True)
        pl = _player(self.owner_id)
        have = pl["inventory"].get(cid, 0)
        if have < qty:
            return await _safe_reply(i, f"📦 لا يكفي مخزونك ({have}).", ephemeral=True)
        price = _market_price(cid)
        total = price * qty
        pl["inventory"][cid] = have - qty
        pl["gold"] += total
        _adjust_market(cid, -qty)
        _save_state(STATE)
        await _safe_reply(i, f"✅ بعت {qty} × **{_crops_def()[cid]['name']}** {price}/وحدة. رصيدك الآن: {pl['gold']}.", ephemeral=True)

# ==========================================================
# ⚔️ هجوم / 🛡️ دفاع
# ==========================================================
def _attack_candidates(guild: discord.Guild, exclude_id: int) -> List[discord.Member]:
    return [m for m in guild.members if not m.bot and m.id != exclude_id and _player(m.id)["castle"] >= 1]

def _attack_result(attacker_id: int, defender_id: int) -> Tuple[bool, int]:
    atk = _player(attacker_id)
    df = _player(defender_id)
    attack_power = 1 + sum(atk["inventory"].values()) + len(atk["planting"])
    defense_power = df["defense"] + df["castle"]
    bias = max(0.2, min(0.85, attack_power / (attack_power + defense_power + 1e-9)))
    win = random.random() < bias
    if win:
        loot = max(10, int(0.2 * df["gold"]))
        df["gold"] = max(0, df["gold"] - loot)
        atk["gold"] += loot
        _save_state(STATE)
        return True, loot
    else:
        fine = 10
        atk["gold"] = max(0, atk["gold"] - fine)
        _save_state(STATE)
        return False, fine

class AttackListView(SafeView):
    def __init__(self, owner_id: int, candidates: List[discord.Member], page: int = 0, page_size: int = 5):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.candidates = candidates
        self.page = page
        self.page_size = page_size
        self._rebuild_buttons()

    def _rebuild_buttons(self):
        self.clear_items()
        start = self.page * self.page_size
        chunk = self.candidates[start:start+self.page_size]
        for m in chunk:
            self.add_item(AttackUserButton(self.owner_id, m))
        # تنقل
        if self.page > 0:
            self.add_item(PageButton(self, -1))
        if (self.page + 1) * self.page_size < len(self.candidates):
            self.add_item(PageButton(self, +1))

class AttackUserButton(discord.ui.Button, SafeView):
    def __init__(self, owner_id: int, target: discord.Member):
        discord.ui.Button.__init__(self, label=f"هجوم على {target.display_name}", style=discord.ButtonStyle.danger)
        SafeView.__init__(self, timeout=300)
        self.owner_id = owner_id
        self.target_id = target.id

    async def callback(self, interaction: discord.Interaction):
        try:
            await interaction.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        if interaction.user.id != self.owner_id:
            return await _safe_reply(interaction, "⚠️ هذا الزر ليس لك.", ephemeral=True)

        win, val = _attack_result(self.owner_id, self.target_id)
        defender = interaction.guild.get_member(self.target_id)
        if win:
            msg = f"⚔️ **{interaction.user.mention}** هاجم **{defender.mention if defender else self.target_id}** وانتصر!\n🏴‍☠️ غنيمة: **{val}** ذهب."
        else:
            msg = f"🛡️ **{interaction.user.mention}** فشل بالهجوم على **{defender.mention if defender else self.target_id}**!\n💸 خسر **{val}** ذهب."
        try:
            await interaction.channel.send(msg)
        except Exception:
            pass
        await _safe_reply(interaction, "تم تنفيذ المعركة ✅", ephemeral=True)

class PageButton(discord.ui.Button):
    def __init__(self, parent: AttackListView, delta: int):
        label = "◀️ السابق" if delta < 0 else "التالي ▶️"
        super().__init__(label=label, style=discord.ButtonStyle.secondary, row=4)
        self.parent_view = parent
        self.delta = delta

    async def callback(self, interaction: discord.Interaction):
        try:
            await interaction.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        if interaction.user.id != self.parent_view.owner_id:
            return await _safe_reply(interaction, "⚠️ هذه اللوحة ليست لك.", ephemeral=True)
        self.parent_view.page = max(0, self.parent_view.page + self.delta)
        self.parent_view._rebuild_buttons()
        await interaction.followup.send("—", view=self.parent_view, ephemeral=True)

# دفاع بأنواع وتكاليف
DEF_TYPES = [
    ("جدار",   1, 50),
    ("حُرّاس", 2, 90),
    ("برج",    3, 140),
]

class DefenseView(SafeView):
    def __init__(self, owner_id: int):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        for name, inc, base_cost in DEF_TYPES:
            self.add_item(DefenseButton(owner_id, name, inc, base_cost))

class DefenseButton(discord.ui.Button):
    def __init__(self, owner_id: int, name: str, inc: int, base_cost: int):
        super().__init__(label=f"{name} (+{inc}) — {base_cost}+", style=discord.ButtonStyle.secondary)
        self.owner_id = owner_id
        self.inc = inc
        self.base_cost = base_cost
        self.name = name

    async def callback(self, i: discord.Interaction):
        try:
            await i.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        if i.user.id != self.owner_id:
            return await _safe_reply(i, "⚠️ هذا الزر ليس لك.", ephemeral=True)

        pl = _player(self.owner_id)
        # التكلفة تتدرّج مع المستوى الحالي
        cost = self.base_cost + pl["defense"] * 15
        if pl["gold"] < cost:
            return await _safe_reply(i, f"💰 تحتاج {cost} ذهب. رصيدك: {pl['gold']}.", ephemeral=True)
        pl["gold"] -= cost
        pl["defense"] += self.inc
        _save_state(STATE)
        await _safe_reply(i, f"🛡️ بنيت **{self.name}** — الدفاع الآن: **{pl['defense']}** (خصم {cost} ذهب).", ephemeral=True)

# ==========================================================
# 🤝 تحالفات + مكافأة يومية
# ==========================================================
class AllianceInviteButtons(SafeView):
    def __init__(self, requester_id: int, target_id: int, alliance_name: str):
        super().__init__(timeout=600)
        self.requester_id = requester_id
        self.target_id = target_id
        self.alliance_name = alliance_name

    @discord.ui.button(label="✅ موافق", style=discord.ButtonStyle.success)
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            await interaction.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        if interaction.user.id != self.target_id:
            return await _safe_reply(interaction, "⚠️ هذا الزر ليس لك.", ephemeral=True)

        name = self.alliance_name
        al = STATE["alliances"].setdefault(name, {"members": [], "vault": 0})
        for uid in [self.requester_id, self.target_id]:
            suid = str(uid)
            if suid not in al["members"]:
                al["members"].append(suid)
            _player(uid)["alliance"] = name

        STATE["pending_alliance"].pop(str(self.target_id), None)
        _save_state(STATE)

        await _safe_reply(interaction, f"🤝 انضممت لتحالف **{name}**.", ephemeral=True)
        try:
            await interaction.message.edit(content=f"🤝 {interaction.user.mention} انضم للتحالف **{name}**!", view=None)
        except Exception:
            pass

    @discord.ui.button(label="❌ رفض", style=discord.ButtonStyle.danger)
    async def decline(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            await interaction.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        if interaction.user.id != self.target_id:
            return await _safe_reply(interaction, "⚠️ هذا الزر ليس لك.", ephemeral=True)
        STATE["pending_alliance"].pop(str(self.target_id), None)
        _save_state(STATE)
        await _safe_reply(interaction, "❌ تم رفض طلب التحالف.", ephemeral=True)
        try:
            await interaction.message.edit(content="❌ تم الرفض.", view=None)
        except Exception:
            pass

class AllianceListView(SafeView):
    def __init__(self, owner_id: int, members: List[discord.Member], page: int = 0, page_size: int = 5):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.members = members
        self.page = page
        self.page_size = page_size
        self._rebuild()

    def _rebuild(self):
        self.clear_items()
        start = self.page * self.page_size
        chunk = self.members[start:start+self.page_size]
        for m in chunk:
            self.add_item(AllianceInviteButton(self.owner_id, m))
        if self.page > 0:
            self.add_item(AlliancePageButton(self, -1))
        if (self.page + 1) * self.page_size < len(self.members):
            self.add_item(AlliancePageButton(self, +1))

class AllianceInviteButton(discord.ui.Button):
    def __init__(self, owner_id: int, target: discord.Member):
        super().__init__(label=f"دعوة {target.display_name}", style=discord.ButtonStyle.primary)
        self.owner_id = owner_id
        self.target_id = target.id

    async def callback(self, i: discord.Interaction):
        try:
            await i.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        if i.user.id != self.owner_id:
            return await _safe_reply(i, "⚠️ هذا الزر ليس لك.", ephemeral=True)
        name = _player(self.owner_id)["alliance"] or f"Alliance-{self.owner_id}"
        STATE["pending_alliance"][str(self.target_id)] = {"from": self.owner_id, "name": name}
        _save_state(STATE)
        view = AllianceInviteButtons(self.owner_id, self.target_id, name)
        await i.channel.send(f"📨 <@{self.target_id}> تلقّى دعوة تحالف من <@{self.owner_id}> (**{name}**)", view=view)
        await _safe_reply(i, "📨 أُرسلت الدعوة.", ephemeral=True)

class AlliancePageButton(discord.ui.Button):
    def __init__(self, parent: AllianceListView, delta: int):
        label = "◀️ السابق" if delta < 0 else "التالي ▶️"
        super().__init__(label=label, style=discord.ButtonStyle.secondary, row=4)
        self.parent_view = parent
        self.delta = delta

    async def callback(self, interaction: discord.Interaction):
        try:
            await interaction.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        if interaction.user.id != self.parent_view.owner_id:
            return await _safe_reply(interaction, "⚠️ هذه اللوحة ليست لك.", ephemeral=True)
        self.parent_view.page = max(0, self.parent_view.page + self.delta)
        self.parent_view._rebuild()
        await interaction.followup.send("—", view=self.parent_view, ephemeral=True)

class AllianceView(SafeView):
    def __init__(self, owner_id: int):
        super().__init__(timeout=300)
        self.owner_id = owner_id

    @discord.ui.button(label="🏁 أنشئ/سمِّ التحالف", style=discord.ButtonStyle.primary, row=0)
    async def create(self, i: discord.Interaction, b: discord.ui.Button):
        try:
            await i.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        uid = self.owner_id
        p = _player(uid)
        name = p["alliance"] or f"Alliance-{uid}"
        al = STATE["alliances"].setdefault(name, {"members": [], "vault": 0})
        suid = str(uid)
        if suid not in al["members"]:
            al["members"].append(suid)
        p["alliance"] = name
        _save_state(STATE)
        await _safe_reply(i, f"✅ تحالفك الآن: **{name}**.", ephemeral=True)

    @discord.ui.button(label="📨 قائمة دعوات (أزرار)", style=discord.ButtonStyle.secondary, row=0)
    async def invite(self, i: discord.Interaction, b: discord.ui.Button):
        try:
            await i.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        guild = i.guild
        others = [m for m in guild.members if not m.bot and m.id != self.owner_id]
        if not others:
            return await _safe_reply(i, "⚠️ لا يوجد أعضاء للدعوة.", ephemeral=True)
        await _safe_reply(i, "اختر من يريد الانضمام:", ephemeral=True)
        await i.followup.send("—", view=AllianceListView(self.owner_id, others), ephemeral=True)

    @discord.ui.button(label="💰 سحب مكافأة اليوم", style=discord.ButtonStyle.success, row=1)
    async def daily(self, i: discord.Interaction, b: discord.ui.Button):
        try:
            await i.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        p = _player(self.owner_id)
        if not p["alliance"]:
            return await _safe_reply(i, "⚠️ لست في تحالف.", ephemeral=True)
        today = _today_key()
        if p["last_daily"] == today:
            return await _safe_reply(i, "✅ استلمت مكافأة اليوم مسبقًا.", ephemeral=True)

        al = STATE["alliances"].get(p["alliance"], {"members": []})
        members = len(al.get("members", []))
        reward = 5 + members * 2
        p["gold"] += reward
        p["last_daily"] = today
        _save_state(STATE)
        await _safe_reply(i, f"💰 استلمت مكافأة اليوم **{reward}** ذهب.", ephemeral=True)

    @discord.ui.button(label="ℹ️ معلومات تحالفي", style=discord.ButtonStyle.gray, row=1)
    async def info(self, i: discord.Interaction, b: discord.ui.Button):
        try:
            await i.response.defer(ephemeral=True)
        except discord.InteractionResponded:
            pass
        p = _player(self.owner_id)
        if not p["alliance"]:
            return await _safe_reply(i, "⚠️ لا تملك تحالفًا بعد.", ephemeral=True)
        al = STATE["alliances"].get(p["alliance"], {"members": [], "vault": 0})
        e = discord.Embed(title=f"🤝 {p['alliance']}", color=discord.Color.blurple())
        e.add_field(name="الأعضاء", value=str(len(al["members"])))
        e.add_field(name="الخزينة", value=str(al.get("vault", 0)))
        names = []
        guild = i.guild
        for suid in al["members"]:
            m = guild.get_member(int(suid))
            names.append(m.display_name if m else suid)
        e.add_field(name="القائمة", value=", ".join(names) if names else "لا أحد", inline=False)
        await _safe_reply(i, embed=e, ephemeral=True)

# ==========================================================
# 📊 إحصاءات/لوحة اقتصاد
# ==========================================================
def _economy_top(guild: discord.Guild, limit: int = 10) -> List[Tuple[str, int]]:
    global STATE
    STATE = _ensure_defaults(STATE)
    pairs = []
    for suid, pdata in STATE["players"].items():
        uid = int(suid)
        name = str(uid)
        m = guild.get_member(uid)
        if m:
            name = m.display_name
        pairs.append((name, int(pdata.get("gold", 0))))
    pairs.sort(key=lambda x: x[1], reverse=True)
    return pairs[:limit]

# ==========================================================
# 👑 لوحة المملكة الرئيسية
# ==========================================================
class KingdomMainView(SafeView):
    def __init__(self, user_id: int):
        super().__init__(timeout=900)
        self.user_id = user_id

    async def _gate(self, i: discord.Interaction) -> bool:
        if i.user.id != self.user_id:
            await _safe_reply(i, "⚠️ هذه اللوحة ليست لك.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="🌱 زراعة (قائمة+كبسات)", style=discord.ButtonStyle.success, row=0)
    async def farm(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        await _safe_reply(i, "اختر/تابع الزراعة:", ephemeral=True)
        await i.followup.send("—", view=FarmingView(self.user_id), ephemeral=True)

    @discord.ui.button(label="🧺 حصاد الجاهز", style=discord.ButtonStyle.primary, row=0)
    async def harvest(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        pl = _player(self.user_id)
        ready = [x for x in pl["planting"] if x["ready_at"] <= _now_ts()]
        if not ready:
            if pl["planting"]:
                texts = [f"• { _crops_def()[x['crop']]['name'] }: { _format_time_left(x['ready_at']) }"
                         for x in pl["planting"]]
                return await _safe_reply(i, "⏳ لم يجهز شيء بعد:\n" + "\n".join(texts), ephemeral=True)
            return await _safe_reply(i, "لا يوجد مزروعات حالياً.", ephemeral=True)

        total = 0
        for x in list(ready):
            pl["inventory"][x["crop"]] = pl["inventory"].get(x["crop"], 0) + 1
            pl["planting"].remove(x)
            total += 1
        _save_state(STATE)
        await _safe_reply(i, f"🧺 حصدت **{total}** وحدة (أُضيفت للمخزون).", ephemeral=True)

    @discord.ui.button(label="🛒 سوق", style=discord.ButtonStyle.secondary, row=1)
    async def market(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        await _safe_reply(i, "افتح السوق:", ephemeral=True)
        await i.followup.send("—", view=MarketView(self.user_id), ephemeral=True)

    @discord.ui.button(label="⚔️ هجوم (أسماء + صفحات)", style=discord.ButtonStyle.danger, row=1)
    async def attack(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        guild = i.guild
        if not guild:
            return await _safe_reply(i, "❌ لا يعمل هنا.", ephemeral=True)
        candidates = _attack_candidates(guild, i.user.id)
        if not candidates:
            return await _safe_reply(i, "لا يوجد لاعبين عندهم قلاع.", ephemeral=True)
        await _safe_reply(i, "🎯 اختر الهدف:", ephemeral=True)
        await i.followup.send("—", view=AttackListView(self.user_id, candidates), ephemeral=True)

    @discord.ui.button(label="🛡️ دفاع (أنواع)", style=discord.ButtonStyle.secondary, row=2)
    async def defend(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        pl = _player(self.user_id)
        await _safe_reply(i, f"🛡️ دفاعك الحالي: **{pl['defense']}** — اختر نوع البناء:", ephemeral=True)
        await i.followup.send("—", view=DefenseView(self.user_id), ephemeral=True)

    @discord.ui.button(label="🤝 تحالف", style=discord.ButtonStyle.secondary, row=2)
    async def alliance(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        await _safe_reply(i, "لوحة التحالفات:", ephemeral=True)
        await i.followup.send("—", view=AllianceView(self.user_id), ephemeral=True)

    @discord.ui.button(label="📊 إحصاءات", style=discord.ButtonStyle.gray, row=3)
    async def stats(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        pl = _player(self.user_id)
        e = discord.Embed(title="📊 مملكتي", color=discord.Color.gold())
        e.add_field(name="💰 ذهب", value=str(pl["gold"]))
        e.add_field(name="🛡️ دفاع", value=str(pl["defense"]))
        e.add_field(name="🏰 القلعة", value=str(pl["castle"]))
        inv = pl["inventory"]
        inv_txt = "\n".join([f"{_crops_def()[k]['name']}: {v}" for k, v in inv.items()]) or "لا شيء"
        e.add_field(name="📦 المخزون", value=inv_txt, inline=False)
        if pl["planting"]:
            grow_txt = "\n".join([f"{_crops_def()[x['crop']]['name']}: { _format_time_left(x['ready_at']) }"
                                  for x in pl["planting"]])
            e.add_field(name="🌱 قيد النمو", value=grow_txt, inline=False)
        e.add_field(name="🤝 تحالف", value=pl["alliance"] or "بدون", inline=False)
        # توب 5 لمحة
        if i.guild:
            pairs = _economy_top(i.guild, limit=5)
            top_txt = "\n".join([f"{idx+1}. {n} — {g}💰" for idx, (n, g) in enumerate(pairs)]) or "لا أحد"
            e.add_field(name="🏆 توب 5", value=top_txt, inline=False)
        await _safe_reply(i, embed=e, ephemeral=True)

    @discord.ui.button(label="🏆 TOP 10", style=discord.ButtonStyle.blurple, row=3)
    async def top(self, i: discord.Interaction, b: discord.ui.Button):
        if not await self._gate(i): return
        pairs = _economy_top(i.guild, limit=10)
        lines = [f"**{idx+1}.** {name} — {gold}💰" for idx, (name, gold) in enumerate(pairs)]
        await _safe_reply(i, "🏆 **أغنى 10 لاعبين:**\n" + ("\n".join(lines) if lines else "لا أحد بعد."), ephemeral=True)

# ==========================================================
# ⚙️ الكوغ + الأمر
# ==========================================================
class KingdomCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="kingdom", description="افتح لوحة المملكة الخاصة بك.")
    async def kingdom(self, interaction: discord.Interaction):
        try:
            await interaction.response.defer(ephemeral=True, thinking=False)
        except discord.InteractionResponded:
            pass

        _player(interaction.user.id)  # تأمين إنشاء اللاعب
        v = KingdomMainView(user_id=interaction.user.id)
        await _safe_reply(interaction, "👑 **لوحة المملكة** — استخدم الأزرار:", ephemeral=True)
        try:
            await interaction.followup.send("—", view=v, ephemeral=True)
        except Exception:
            await interaction.channel.send(f"{interaction.user.mention}\n👑 لوحة المملكة:", view=v)

async def setup(bot: commands.Bot):
    await bot.add_cog(KingdomCog(bot))
