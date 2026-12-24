import discord
from discord.ext import commands
from db import players, Player, generate_item_uid
from cogs.winterfest import today, get_wf, ICE, SF_ICON, EVENT_NAME, EVENT_START, EVENT_END
from rarity import rarity_icon
from stats import derive_item_pct

LABELS = {'hp': 'HP', 'str': 'STR', 'def': 'DEF', 'mag': 'Magic Power'}
SLOT_NAMES = {'weapon': 'Weapon', 'armor': 'Body Armor', 'head_armor': 'Head Armor', 'pet': 'Pet'}

EVENT_SHOP = [
    {"id": 1, "name": "Snowflake Pendant", "rarity": "Epic", "type": "head_armor",
     "stats": {"hp": 100}, "pct": {"hp": 14, "def": 7}, "price": 2500},
    {"id": 2, "name": "Candy Cane Blade", "rarity": "Epic", "type": "weapon",
     "stats": {"str": 60}, "pct": {"str": 14, "hp": 7}, "price": 4000},
    {"id": 3, "name": "Frostguard Cloak", "rarity": "Epic", "type": "armor",
     "stats": {"def": 80, "hp": 60}, "pct": {"def": 14, "hp": 7}, "price": 6000},
    {"id": 4, "name": "Aurora Staff", "rarity": "Legendary", "type": "weapon",
     "stats": {"mag": 150, "str": 60}, "pct": {"str": 20, "mag": 10}, "price": 10000},
    {"id": 5, "name": "Frost Direwolf", "rarity": "Legendary", "type": "pet",
     "stats": {"str": 200, "def": 90}, "price": 15000,
     "passive": "Winter's Bite", "passive_desc": "+12% damage dealt to bosses"},
    {"id": 6, "name": "Winter King's Crown", "rarity": "Mythic", "type": "head_armor",
     "stats": {"hp": 900, "def": 800}, "pct": {"hp": 28, "def": 14}, "price": 20000},
    {"id": 7, "name": "Aurora Phoenix", "rarity": "Mythic", "type": "pet",
     "stats": {"mag": 300, "hp": 260}, "price": 28000,
     "passive": "Aurora Rebirth", "passive_desc": "Revives once per battle at 20% HP"},
    {"id": 8, "name": "Celestial Frost Wings", "rarity": "Divine", "type": "armor",
     "stats": {"def": 1600, "hp": 1100}, "pct": {"def": 34, "hp": 17}, "price": 40000},
]

EVENT_ONLY_PETS = [
    {"name": "Winter Dragon", "rarity": "Celestial", "stats": {"str": 300, "hp": 270, "def": 150},
     "passive": "Frozen Majesty", "passive_desc": "+10% to all stats"},
]


def bonus_text(item, is_pet):
    pct = derive_item_pct(item, is_pet=is_pet)
    return ", ".join(f"+{v:g}% {LABELS[k]}" for k, v in pct.items()) or "-"


def register_event_pets():
    try:
        from cogs.shop import PETS
    except Exception as e:
        print(f"Could not register event pets: {e}")
        return
    names = {p.get('name') for p in PETS}
    next_id = max([p.get('id', 0) for p in PETS] + [0]) + 1
    sources = [i for i in EVENT_SHOP if i['type'] == 'pet'] + EVENT_ONLY_PETS
    for src in sources:
        if src['name'] in names:
            continue
        entry = {
            'id': next_id, 'name': src['name'], 'rarity': src['rarity'], 'type': 'pet',
            'price': 0, 'stats': dict(src['stats']), 'passive': src.get('passive'),
            'passive_desc': src.get('passive_desc'), 'image': None, 'event': True,
        }
        entry['description'] = bonus_text(entry, True) + " (Universal)"
        PETS.append(entry)
        next_id += 1


def do_purchase(user_id, item):
    found = players.search(Player.id == str(user_id))
    if not found:
        return False, "❌ You haven't started yet!"
    p = found[0]
    t = today()
    if t < EVENT_START or t > EVENT_END:
        return False, f"❄️ {EVENT_NAME} isn't running right now."
    wf = get_wf(p)
    bought = list(wf.get('bought', []))
    if item['type'] == 'pet' and item['id'] in bought:
        return False, "❌ You already bought this pet!"
    if wf['snowflakes'] < item['price']:
        return False, f"❌ Not enough Snowflakes! Cost: `{item['price']:,}` • You have: `{wf['snowflakes']:,}`"
    is_pet = item['type'] == 'pet'
    new_item = {
        'uid': generate_item_uid(),
        'name': item['name'],
        'rarity': item['rarity'],
        'type': item['type'],
        'description': bonus_text(item, is_pet) + " (Universal)",
        'stats': dict(item['stats']),
    }
    for field in ('passive', 'passive_desc', 'pct'):
        if item.get(field):
            new_item[field] = item[field]
    inv = p.get('inventory', [])
    inv.append(new_item)
    wf['snowflakes'] -= item['price']
    bought.append(item['id'])
    wf['bought'] = bought
    players.update({'wf': wf, 'inventory': inv}, Player.id == str(user_id))
    return True, f"✅ Bought **{item['name']}**! Item ID: `{new_item['uid']}`\nSnowflakes left: {SF_ICON} `{wf['snowflakes']:,}`"


class ConfirmBuy(discord.ui.View):
    def __init__(self, ctx, item):
        super().__init__(timeout=30)
        self.ctx = ctx
        self.item = item
        self.done = False
        self.message = None

    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your purchase!", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Buy", emoji="✅", style=discord.ButtonStyle.green)
    async def yes(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.done:
            return
        self.done = True
        ok, text = do_purchase(self.ctx.author.id, self.item)
        embed = discord.Embed(title="🎄 Purchase Complete" if ok else "❌ Purchase Failed",
                              description=text, color=ICE)
        await interaction.response.edit_message(embed=embed, view=None)
        self.stop()

    @discord.ui.button(label="Cancel", emoji="❌", style=discord.ButtonStyle.red)
    async def no(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.done = True
        await interaction.response.edit_message(
            embed=discord.Embed(description="Purchase cancelled.", color=ICE), view=None)
        self.stop()

    async def on_timeout(self):
        if self.message and not self.done:
            try:
                await self.message.edit(
                    embed=discord.Embed(description="⏰ Purchase expired.", color=ICE), view=None)
            except Exception:
                pass


def shop_line(it):
    slot = SLOT_NAMES.get(it['type'], it['type'])
    bonus = bonus_text(it, it['type'] == 'pet')
    line = (f"`{it['id']}` {rarity_icon(it['rarity'])} **{it['name']}** `[{slot}]`\n"
            f"┗ {bonus} • {SF_ICON} `{it['price']:,}`")
    if it.get('passive'):
        line += f"\n┗ 🌟 **{it['passive']}**: {it['passive_desc']}"
    return line


class EventShop(commands.Cog, name="EventShop"):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="eshop", aliases=["eventshop"])
    async def eshop(self, ctx, action: str = None, item_id: int = None):
        found = players.search(Player.id == str(ctx.author.id))
        if not found:
            await ctx.send(embed=discord.Embed(
                description="❌ You haven't started yet! Use `!start`", color=ICE))
            return
        t = today()
        if t < EVENT_START or t > EVENT_END:
            await ctx.send(embed=discord.Embed(
                description=f"❄️ The {EVENT_NAME} shop is closed.", color=ICE))
            return
        wf = get_wf(found[0])

        if action and action.lower() == 'buy':
            item = next((i for i in EVENT_SHOP if i['id'] == item_id), None)
            if item_id is None or not item:
                await ctx.send(embed=discord.Embed(
                    description="Usage: `!eshop buy <id>` — see the ids in `!eshop`", color=ICE))
                return
            embed = discord.Embed(
                title="🎄 Confirm Purchase",
                description=(f"Buy **{item['name']}** for {SF_ICON} `{item['price']:,}`?\n"
                             f"Your balance: {SF_ICON} `{wf['snowflakes']:,}`"),
                color=ICE)
            view = ConfirmBuy(ctx, item)
            view.message = await ctx.send(embed=embed, view=view)
            return

        lines = "\n".join(shop_line(i) for i in EVENT_SHOP)
        embed = discord.Embed(
            title=f"{SF_ICON} {EVENT_NAME.upper()} SHOP",
            description=f"{SF_ICON} **Balance:** `{wf['snowflakes']:,}`\n━━━━━━━━━━━━━━━━━━━━━━\n{lines}",
            color=ICE)
        embed.set_footer(text="Buy with !eshop buy <id> • Each pet can be bought once")
        await ctx.send(embed=embed)


async def setup(bot):
    register_event_pets()
    await bot.add_cog(EventShop(bot))
