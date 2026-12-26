import discord
from discord.ext import commands
from db import players, Player
from main import format_number, NC_ICON, SS_ICON, NC_BUTTON_EMOJI, SS_BUTTON_EMOJI

GOLD = 0xFFD700

RACES = {
    "Human":     {"rarity": "Common",    "rarity_icon": "⭐"},
    "Halfblood": {"rarity": "Common",    "rarity_icon": "⭐"},
    "Kobold":    {"rarity": "Common",    "rarity_icon": "⭐"},
    "Elf":       {"rarity": "Rare",      "rarity_icon": "💎"},
    "Beastkin":  {"rarity": "Rare",      "rarity_icon": "💎"},
    "Dragon-kin":{"rarity": "Primordial","rarity_icon": "👑"},
    "Seraphim":  {"rarity": "Primordial","rarity_icon": "👑"},
}

ORIGIN_ICONS = {
    "Normal": "🌱",
    "Reincarnation": "🔄",
    "Teleported": "⚡"
}

def exp_required(level):
    from main import exp_required as _exp_required
    return _exp_required(level)

NEXITE_ICON = "<:nexite:1567658459342831636>"

def lv_tag(item):
    if item.get('type') in ('weapon', 'armor', 'head_armor', 'body_armor'):
        return f" `Lv.{item.get('upgrade_level', 1)}`"
    return ''


from rarity import rarity_icon


class InvFilterSelect(discord.ui.Select):
    def __init__(self, view_ref):
        self.view_ref = view_ref
        options = [
            discord.SelectOption(label="All Items", value="all", emoji="📦"),
            discord.SelectOption(label="Common", value="rarity:Common", emoji=rarity_icon("Common")),
            discord.SelectOption(label="Uncommon", value="rarity:Uncommon", emoji=rarity_icon("Uncommon")),
            discord.SelectOption(label="Rare", value="rarity:Rare", emoji=rarity_icon("Rare")),
            discord.SelectOption(label="Epic", value="rarity:Epic", emoji=rarity_icon("Epic")),
            discord.SelectOption(label="Legendary", value="rarity:Legendary", emoji=rarity_icon("Legendary")),
            discord.SelectOption(label="Mythic", value="rarity:Mythic", emoji=rarity_icon("Mythic")),
            discord.SelectOption(label="Godly", value="rarity:Godly", emoji=rarity_icon("Godly")),
            discord.SelectOption(label="Divine", value="rarity:Divine", emoji=rarity_icon("Divine")),
            discord.SelectOption(label="Celestial", value="rarity:Celestial", emoji=rarity_icon("Celestial")),
            discord.SelectOption(label="Locked (Equipped)", value="locked", emoji="🔒"),
            discord.SelectOption(label="Unlocked (Unequipped)", value="unlocked", emoji="🔓"),
            discord.SelectOption(label="Materials & Drops", value="materials_drops", emoji="🧪"),
            discord.SelectOption(label="Pets", value="type:pet", emoji="🐾"),
            discord.SelectOption(label="Head Armor", value="type:head_armor", emoji="🪖"),
            discord.SelectOption(label="Body Armor", value="type:body_armor", emoji="🛡️"),
            discord.SelectOption(label="Weapons", value="type:weapon", emoji="⚔️"),
            discord.SelectOption(label="Potions/Consumables", value="type:consumable", emoji="🧴"),
        ]
        super().__init__(placeholder="🔎 Filter Inventory", min_values=1, max_values=1, options=options, row=2)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.view_ref.ctx.author.id:
            await interaction.response.send_message("This isn't your inventory!", ephemeral=True)
            return
        self.view_ref.active_filter = self.values[0]
        self.view_ref.page = 1
        await interaction.response.edit_message(embed=self.view_ref.build_embed(), view=self.view_ref)

class InvView(discord.ui.View):
    from rarity import RARITY_ICONS as _SHARED_RARITY_ICONS
    RARITY_ICONS = _SHARED_RARITY_ICONS
    LEGENDARY_PLUS = {"Legendary", "Mythic", "Divine", "Celestial", "Godly"}
    PER_PAGE = 10

    def __init__(self, ctx, target, inv):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.target = target
        self.full_inv = inv
        self.inv = inv
        self.page = 1
        self.active_filter = "all"
        self.add_item(InvFilterSelect(self))

    def _apply_filter(self):
        p = players.search(Player.id == str(self.target.id))
        equipped_uids = set()
        if p:
            eq = p[0].get('equipped', {})
            equipped_uids = {v['uid'] for v in eq.values() if v and isinstance(v, dict) and 'uid' in v}

        f = self.active_filter
        if f == "all":
            filtered = self.full_inv
        elif f == "locked":
            filtered = [i for i in self.full_inv if i.get('uid') in equipped_uids]
        elif f == "unlocked":
            filtered = [i for i in self.full_inv if i.get('uid') not in equipped_uids]
        elif f == "materials_drops":
            filtered = [i for i in self.full_inv if i.get('type') in ('material', 'drop', 'raid_drop')]
        elif f.startswith("rarity:"):
            rarity = f.split(":", 1)[1]
            filtered = [i for i in self.full_inv if i.get('rarity') == rarity]
        elif f == "type:consumable":
            filtered = [i for i in self.full_inv if i.get('type') in ('consumable', 'buff')]
        elif f.startswith("type:"):
            type_val = f.split(":", 1)[1]
            filtered = [i for i in self.full_inv if i.get('type') == type_val]
        else:
            filtered = self.full_inv
        self.inv = filtered

    def build_embed(self):
        self._apply_filter()
        total = len(self.inv)
        total_pages = max(1, (total + self.PER_PAGE - 1) // self.PER_PAGE)
        self.page = max(1, min(self.page, total_pages))
        start = (self.page - 1) * self.PER_PAGE
        page_items = self.inv[start:start + self.PER_PAGE]

        p = players.search(Player.id == str(self.target.id))
        equipped_uids = set()
        if p:
            eq = p[0].get('equipped', {})
            equipped_uids = {v['uid'] for v in eq.values() if v and isinstance(v, dict) and 'uid' in v}

        embed = discord.Embed(title=f"🎒 {self.target.name}'s Inventory", color=GOLD)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        if not self.inv:
            embed.add_field(name="Empty", value="No items!\nBuy from `!shop` or earn from battles.", inline=False)
        else:
            items_text = ""
            for item in page_items:
                icon = self.RARITY_ICONS.get(item.get('rarity', ''), '❔')
                lock = " 🔒" if item.get('uid') in equipped_uids else ""
                items_text += f"{icon} ({item.get('uid', '?')}) **{item['name']}**{lv_tag(item)} — `{item.get('rarity', '?')}`{lock}\n"
            embed.add_field(name=f"Items ({start+1}–{min(start+self.PER_PAGE, total)} of {total})", value=items_text or "—", inline=False)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.add_field(name="Commands", value="`!ie <id>` Equip • `!iue <slot>` Unequip • `!usebuff <id>` Use Buff • `!sell <id>` Sell • `!ma <id> <price>` Market", inline=False)
        embed.set_thumbnail(url=self.target.display_avatar.url)
        embed.set_footer(text=f"Page {self.page}/{total_pages} • Nexworld RPG")
        return embed

    @discord.ui.button(label="◀ Prev", style=discord.ButtonStyle.grey)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your inventory!", ephemeral=True)
            return
        if self.page > 1:
            self.page -= 1
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Next ▶", style=discord.ButtonStyle.grey)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your inventory!", ephemeral=True)
            return
        total_pages = max(1, (len(self.inv) + self.PER_PAGE - 1) // self.PER_PAGE)
        if self.page < total_pages:
            self.page += 1
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


class LbView(discord.ui.View):
    PER_PAGE = 10
    RANK_ORDER_LB = ["F", "E", "D", "C", "B", "A", "S"]
    RANK_ICONS_LB = {"F": "🩶", "E": "🤍", "D": "🩵", "C": "💚", "B": "💛", "A": "🧡", "S": "❤️"}

    CATEGORIES = {
        "level":      ("⚡ Leaderboard — Level",      lambda p: p.get('level', 1),      lambda p: f"Level {p.get('level', 1):,}"),
        "coins":      (f"{NC_ICON} Leaderboard — Nexcoins",    lambda p: p.get('nexcoins', 0),    lambda p: f"{NC_ICON} {p.get('nexcoins', 0):,}"),
        "starshards": (f"{SS_ICON} Leaderboard — Starshards",  lambda p: p.get('starshards', 0),  lambda p: f"{SS_ICON} {p.get('starshards', 0):,}"),
        "guildrank":  ("🎖️ Leaderboard — Guild Rank", lambda p: LbView.RANK_ORDER_LB.index(p.get('guild_rank', 'F')) if p.get('guild_rank', 'F') in LbView.RANK_ORDER_LB else 0, lambda p: f"{LbView.RANK_ICONS_LB.get(p.get('guild_rank', 'F'), '🩶')} {p.get('guild_rank', 'F')}-Rank"),
    }

    def __init__(self, ctx, category="level"):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.category = category
        self.page = 1

    def build_embed(self):
        all_players = players.all()
        title, key_fn, val_fn = self.CATEGORIES[self.category]
        sorted_p = sorted(all_players, key=key_fn, reverse=True)
        total = len(sorted_p)
        total_pages = max(1, (total + self.PER_PAGE - 1) // self.PER_PAGE)
        self.page = max(1, min(self.page, total_pages))
        start = (self.page - 1) * self.PER_PAGE
        page_players = sorted_p[start:start + self.PER_PAGE]

        embed = discord.Embed(title=title, color=GOLD)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        medals = ["🥇", "🥈", "🥉"]
        lb_text = ""
        for i, player in enumerate(page_players):
            rank = start + i
            medal = medals[rank] if rank < 3 else f"`#{rank+1}`"
            lb_text += f"{medal} **{player['name']}** — {val_fn(player)}\n"
        embed.add_field(name=f"Rankings ({start+1}–{min(start+self.PER_PAGE, total)} of {total})", value=lb_text or "No players yet!", inline=False)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.set_footer(text=f"Page {self.page}/{total_pages} • Use buttons to change page or category")
        return embed

    @discord.ui.button(label="◀ Prev", style=discord.ButtonStyle.grey, row=0)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your leaderboard!", ephemeral=True)
            return
        if self.page > 1:
            self.page -= 1
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Next ▶", style=discord.ButtonStyle.grey, row=0)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your leaderboard!", ephemeral=True)
            return
        total_pages = max(1, (len(players.all()) + self.PER_PAGE - 1) // self.PER_PAGE)
        if self.page < total_pages:
            self.page += 1
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="⚡ Level", style=discord.ButtonStyle.blurple, row=1)
    async def cat_level(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your leaderboard!", ephemeral=True)
            return
        self.category = "level"
        self.page = 1
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Nexcoins", style=discord.ButtonStyle.blurple, row=1, emoji=NC_BUTTON_EMOJI)
    async def cat_coins(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your leaderboard!", ephemeral=True)
            return
        self.category = "coins"
        self.page = 1
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="Starshards", style=discord.ButtonStyle.blurple, row=1, emoji=SS_BUTTON_EMOJI)
    async def cat_ss(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your leaderboard!", ephemeral=True)
            return
        self.category = "starshards"
        self.page = 1
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="🎖️ Guild Rank", style=discord.ButtonStyle.blurple, row=1)
    async def cat_guildrank(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your leaderboard!", ephemeral=True)
            return
        self.category = "guildrank"
        self.page = 1
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


class HelpView(discord.ui.View):
    def __init__(self, ctx, pages):
        super().__init__(timeout=120)
        self.ctx = ctx
        self.pages = pages
        self.page = 0
        self.message = None
        for i, e in enumerate(pages):
            e.set_footer(text=f"✨ Nexworld RPG • Page {i + 1}/{len(pages)}")
        self._sync()

    def _sync(self):
        self.children[0].disabled = self.page == 0
        self.children[1].disabled = self.page == len(self.pages) - 1

    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your help menu!", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="◀ Previous", style=discord.ButtonStyle.grey)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page = max(0, self.page - 1)
        self._sync()
        await interaction.response.edit_message(embed=self.pages[self.page], view=self)

    @discord.ui.button(label="Next ▶", style=discord.ButtonStyle.grey)
    async def next_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.page = min(len(self.pages) - 1, self.page + 1)
        self._sync()
        await interaction.response.edit_message(embed=self.pages[self.page], view=self)

    async def on_timeout(self):
        if self.message:
            try:
                for c in self.children:
                    c.disabled = True
                await self.message.edit(view=self)
            except Exception:
                pass


class Profile(commands.Cog, name="Profile"):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="profile", aliases=["pf"])
    async def profile(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        user_id = str(member.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(
                description=f"❌ {member.name} hasn't started yet!", color=GOLD))
            return

        p = p[0]
        from cogs.guild import get_rank_icon
        race_data = RACES.get(p['race'], {"rarity": "Unknown", "rarity_icon": "❓"})
        level = p.get('level', 1)
        exp = p.get('exp', 0)
        exp_needed = exp_required(level)
        rebirths = p.get('rebirths', 0)
        rebirth_bonus = p.get('rebirth_bonus', 0)
        equipped = p.get('equipped', {})

        embed = discord.Embed(title=f"📜 {member.name}'s Chronicle", color=GOLD)
        embed.add_field(
            name="🌍 Identity",
            value=f"{race_data['rarity_icon']} **Race:** {p['race']} `{race_data['rarity']}`\n"
                  f"{ORIGIN_ICONS.get(p['origin'], '❓')} **Origin:** {p['origin']}\n"
                  f"<:lvl:1533458636481757374> **Level:** {level}\n"
                  f"🎖️ **Guild Rank:** {get_rank_icon(p.get('guild_rank', 'F'))} {p.get('guild_rank', 'F')}-Rank\n"
                  f"<:exp:1530891250486611968> **EXP:** {format_number(exp)} / {format_number(exp_needed)}\n"
                  f"🔁 **Rebirths:** {rebirths}" + (f" `+{rebirth_bonus}% stats`" if rebirths > 0 else ""),
            inline=False)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        from stats import get_effective_stats, magic_bar
        eff, base_s, gear_b = get_effective_stats(p)
        embed.add_field(name="<:hp:1530891103379652749> HP", value=f"`{format_number(eff['hp'])}`", inline=True)
        embed.add_field(name="<:str:1533458366070784000> STR", value=f"`{format_number(eff['str'])}`", inline=True)
        embed.add_field(name="<:def:1530891180173295738> DEF", value=f"`{format_number(eff['def'])}`", inline=True)
        embed.add_field(name="<:magic:1533459066897301514> Magic Power", value=magic_bar(eff['magic_power_pct']), inline=False)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.add_field(
            name="💰 Balance",  # field label kept plain — value shows icons inline
            value=f"{NC_ICON} `{format_number(p.get('nexcoins', 0))}`\n{SS_ICON} `{format_number(p.get('starshards', 0))}`\n<:nexite:1567658459342831636> `{format_number(p.get('nexite', 0))}`",
            inline=False)

        weapon = equipped.get('weapon')
        head = equipped.get('head_armor')
        body = equipped.get('body_armor')
        pet = equipped.get('pet')

        def tag(it):
            if not it:
                return 'None'
            lv = it.get('upgrade_level', 1)
            return it['name'] + (f" +{lv - 1}" if lv > 1 else "")
        equipped_text = (
            f"🪖 Head: `{tag(head)}`\n"
            f"🛡️ Body: `{tag(body)}`\n"
            f"⚔️ Weapon: `{tag(weapon)}`\n"
            f"🐾 Pet: `{tag(pet)}`"
        )
        embed.add_field(name="🎽 Equipped", value=equipped_text, inline=False)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="points", aliases=["stats"])
    async def points(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        user_id = str(member.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ Player not found!", color=GOLD))
            return
        p = p[0]
        unspent = p.get('unspent_points', 0)
        embed = discord.Embed(title=f"✨ {member.name}'s Unspent Points", color=GOLD)
        embed.add_field(name="Unspent Points", value=f"`{unspent:,}`", inline=False)
        embed.add_field(
            name="Current Stats",
            value=f"<:hp:1530891103379652749> HP: `{p.get('hp', 0):,}` • <:str:1533458366070784000> STR: `{p.get('str', 0):,}` • <:magic:1533459066897301514> MAG: `{p.get('mag', 0):,}` • <:def:1530891180173295738> DEF: `{p.get('def', 0):,}`",
            inline=False)
        if unspent > 0:
            embed.add_field(name="How to Spend", value="Use `!assign <stat> <amount>`\nValid stats: `hp`, `str`, `def`, `mag`\n100 `mag` points = 1% Magic Power (max 100%)", inline=False)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="balance", aliases=["bal"])
    async def balance(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        user_id = str(member.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ Player not found!", color=GOLD))
            return
        p = p[0]
        embed = discord.Embed(title=f"{NC_ICON} {member.name}'s Balance", color=GOLD)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.add_field(name=f"{NC_ICON} Nexcoins", value=f"`{p.get('nexcoins', 0):,}`", inline=True)
        embed.add_field(name=f"{SS_ICON} Starshards", value=f"`{p.get('starshards', 0):,}`", inline=True)
        embed.add_field(name=f"{NEXITE_ICON} Nexite", value=f"`{p.get('nexite', 0):,}`", inline=True)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="inventory", aliases=["inv"])
    async def inventory(self, ctx, member: discord.Member = None):
        target = member or ctx.author
        user_id = str(target.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ Player not found!", color=GOLD))
            return
        inv = p[0].get('inventory', [])
        view = InvView(ctx, target, inv)
        await ctx.send(embed=view.build_embed(), view=view)

    @commands.command(name="skills")
    async def skills(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        user_id = str(member.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ Player not found!", color=GOLD))
            return

        p = p[0]
        race = p['race']
        level = p.get('level', 1)

        from main import RACE_SKILLS, get_skill_name, get_skill_effect
        race_skills = RACE_SKILLS[race]
        special = race_skills['special']

        def describe_effect(effect):
            if not effect:
                return "Deals damage."
            t = effect.get('type')
            if t == 'damage':
                return f"Deals damage ({effect.get('dmg_mult', 1.0)}x power)."
            if t == 'heal_and_damage':
                return f"Heals {int(effect.get('heal_pct', 0)*100)}% of your max HP and deals damage ({effect.get('dmg_mult', 1.0)}x power)."
            if t == 'shield':
                return f"Grants a shield absorbing {int(effect.get('shield_pct', 0)*100)}% of your max HP in damage for {effect.get('duration', 1)} turn(s)."
            if t == 'pierce_damage':
                return f"Deals piercing damage ({effect.get('dmg_mult', 1.0)}x power), ignoring {int(effect.get('def_ignore_pct', 0)*100)}% of enemy DEF."
            if t == 'heal':
                return f"Heals {int(effect.get('heal_pct', 0)*100)}% of your max HP."
            if t == 'buff_self':
                return f"Boosts your {effect.get('stat', 'stats')} by {int(effect.get('pct', 0)*100)}% for {effect.get('duration', 1)} turn(s)."
            if t == 'reflect':
                return f"Reflects {int(effect.get('reflect_pct', 0)*100)}% of the enemy's next attack back at them."
            if t == 'damage_self_cost':
                return f"Deals damage ({effect.get('dmg_mult', 1.0)}x power), costing {int(effect.get('hp_cost_pct', 0)*100)}% of your own HP."
            if t == 'hybrid_damage':
                return f"Deals hybrid damage ({effect.get('dmg_mult', 1.0)}x power) using both STR and MAG."
            if t == 'first_strike_damage':
                return f"Deals damage ({effect.get('dmg_mult', 1.0)}x power), with a bonus if used on the first turn."
            if t == 'damage_and_debuff':
                return f"Deals damage ({effect.get('dmg_mult', 1.0)}x power) and reduces the enemy's {effect.get('stat', 'ATK')} by {int(effect.get('pct', 0)*100)}%."
            if t == 'evade':
                return f"Grants a {int(effect.get('chance', 0)*100)}% chance to dodge the enemy's next attack."
            if t == 'dot':
                return f"Poisons the enemy for {int(effect.get('pct', 0)*100)}% of their max HP per turn, over {effect.get('ticks', 1)} turns."
            if t == 'debuff_enemy':
                return f"Reduces the enemy's {effect.get('stat', 'stat')} by {int(effect.get('pct', 0)*100)}%."
            if t == 'damage_and_stun':
                return f"Deals damage ({effect.get('dmg_mult', 1.0)}x power), with a {int(effect.get('stun_chance', 0)*100)}% chance to stun the enemy."
            if t == 'execute_low_hp':
                return f"Deals damage ({effect.get('dmg_mult', 1.0)}x power), stronger the lower your current HP is."
            return "Deals damage."

        embed = discord.Embed(title=f"⚔️ {member.name}'s Skills — {race}", color=GOLD)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)

        for i, skill in enumerate(race_skills['skills']):
            current_name = get_skill_name(race, i, level)
            current_effect = get_skill_effect(race, i, level)
            effect_text = describe_effect(current_effect)
            next_evo = None
            for j, evo_level in enumerate(skill['evo_levels']):
                if level < evo_level:
                    next_evo = f"\nEvolves at level `{evo_level}` → **{skill['evolutions'][j]}**"
                    break
            embed.add_field(
                name=f"Skill {i+1} — **{current_name}**",
                value=f"{effect_text}{next_evo if next_evo else chr(10) + '✅ Max Evolution!'}",
                inline=False)

        if level >= special['unlock_level']:
            embed.add_field(
                name=f"💫 Special — **{special['name']}**",
                value="✅ Unlocked! Use in battle after 2 skill uses.",
                inline=False)
        else:
            embed.add_field(
                name="💫 Special — ???",
                value=f"🔒 Unlocks at level `{special['unlock_level']}`",
                inline=False)

        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="assign")
    async def assign(self, ctx, stat: str = None, amount: int = None):
        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return

        p = p[0]
        valid_stats = ['hp', 'str', 'mag', 'def']

        if not stat or stat.lower() not in valid_stats:
            await ctx.send(embed=discord.Embed(
                description="Usage: `!assign <stat> <amount>`\nValid: `hp`, `str`, `def`, `mag`\nMagic Power: 100 points in `mag` = 1% (max 100%)",
                color=GOLD))
            return

        if not amount or amount <= 0:
            await ctx.send(embed=discord.Embed(description="❌ Enter a valid amount!", color=GOLD))
            return

        unspent = p.get('unspent_points', 0)
        if amount > unspent:
            await ctx.send(embed=discord.Embed(
                description=f"❌ Only `{unspent}` unspent points!",
                color=GOLD))
            return

        stat = stat.lower()
        new_stat = p.get(stat, 0) + amount
        players.update({stat: new_stat, 'unspent_points': unspent - amount}, Player.id == user_id)

        embed = discord.Embed(title="✅ Stats Assigned!", color=GOLD)
        embed.add_field(name=f"Added to {stat.upper()}", value=f"`+{amount}` → `{new_stat:,}`", inline=False)
        embed.add_field(name="Remaining Points", value=f"`{unspent - amount}`", inline=False)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="leaderboard", aliases=["lb"])
    async def leaderboard(self, ctx, category: str = "level"):
        valid = ["level", "coins", "starshards", "guildrank"]
        if category not in valid:
            category = "level"
        view = LbView(ctx, category)
        await ctx.send(embed=view.build_embed(), view=view)

    @commands.command(name="rank")
    async def rank(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        user_id = str(member.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ Player not found!", color=GOLD))
            return

        p = p[0]
        all_players = players.all()
        sorted_p = sorted(all_players, key=lambda x: x.get('level', 1), reverse=True)
        rank_pos = next((i+1 for i, pl in enumerate(sorted_p) if pl['id'] == user_id), None)

        embed = discord.Embed(title=f"🏆 {member.name}'s Rank", color=GOLD)
        embed.add_field(name="Level Rank", value=f"`#{rank_pos}` / `{len(all_players)}`", inline=False)
        embed.add_field(name="Level", value=f"`{p.get('level', 1):,}`", inline=True)
        embed.add_field(name="EXP", value=f"`{p.get('exp', 0):,}`", inline=True)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="race", aliases=["races"])
    async def race(self, ctx):
        from main import RACES as RACE_DATA
        embed = discord.Embed(
            title="🌍 Nexworld Races",
            description="All races and their chances on `!start`",
            color=GOLD)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)

        chances = {
            "Human": "30%", "Halfblood": "25%", "Kobold": "25%",
            "Elf": "10%", "Beastkin": "7%", "Dragon-kin": "2%", "Seraphim": "1%"
        }

        for race_name, data in RACE_DATA.items():
            embed.add_field(
                name=f"{data['rarity_icon']} {race_name} — `{data['rarity']}` ({chances.get(race_name, '?')})",
                value=f"<:hp:1530891103379652749> HP: `{data['hp']}` • <:str:1533458366070784000> STR: `{data['str']}` • <:magic:1533459066897301514> MAG: `{data['mag']}` • <:def:1530891180173295738> DEF: `{data['def']}`",
                inline=False)

        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.add_field(name="💡 Notes",
            value="🔄 Reincarnation → Rare/Primordial only!\n⚡ Teleported → Higher Primordial chance!",
            inline=False)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="help")
    async def help(self, ctx):
        description = (
            "**🌟 STARTING**\n"
            "`!start` • `!daily` • `!hourly` / `!hr`\n"
            "`!explore` / `!e` • `!vote`\n"
            "`!race` / `!races`\n\n"
            "**👤 PROFILE**\n"
            "`!profile` / `!pf` • `!balance` / `!bal`\n"
            "`!inventory` / `!inv` • `!skills`\n"
            "`!points` • `!assign <stat> <amt>`\n"
            "`!rank` • `!leaderboard` / `!lb`\n"
            "`!equipped`\n\n"
            "**⚔️ BATTLE**\n"
            "`!arc` • `!arc <number>`\n"
            "`!battle <number>` / `!b <number>`\n"
            "> ⚠️ You can only fight one battle at a time.\n\n"
            "**🥊 PVP**\n"
            "`!fight @user` — Challenge another player to a duel.\n\n"
            "**👹 RAIDS**\n"
            "`!raid` — Spawn a boss\n"
            "`!raid <id>` — View boss information\n\n"
            "**🏛️ ADVENTURER'S GUILD**\n"
            "`!guild` — Guild rank & information\n"
            "`!guild board` — View quest board\n"
            "`!accept <ID>` — Accept a quest\n"
            "`!report <ID>` — Report a quest\n"
            "`!abandon <ID>` — Abandon a quest\n"
            "`!myquests` / `!mq` — View active quests\n"
            "`!rankup` — Rank up\n"
            "`!gather` — Collect herbs *(5-min CD, quest only)*\n"
            "`!travel` — Delivery mission with encounter\n\n"
            "**🏰 CLANS**\n"
            "`!clan register <name>` — Create a clan *(50,000 NC)*\n"
            "`!clan join <name>` / `!cj <name>` — Join a clan\n"
            "`!clan info <name>` / `!ci <name>` — View clan\n"
            "`!clans` — Clan leaderboard\n"
            "`!clan invite @user` — Invite a player\n"
            "`!clan kick @user` — Kick a player\n"
            "`!clan deposit <amt>` — Deposit Nexcoins\n"
            "`!clan setdesc <text>` — Set clan description\n"
            "`!clan shop` / `!cs` — Clan shop\n"
            "`!inviteonly` / `!io` — Toggle invite-only\n\n"
            "**🎒 ITEMS**\n"
            "`!ie <id>` — Equip item\n"
            "`!iue <slot>` — Unequip item\n"
            "`!usebuff <id>` — Use buff\n"
            "`!sell <id>` — Sell item\n"
            "`!equipped` — View equipped items\n\n"
            "**💰 ECONOMY**\n"
            "`!pay @user <amt>` — Pay a player\n"
            "`!payss @user <amt>` — Transfer Starshards\n"
            "> 💡 Shortcuts: `10k` = 10,000 • `1m` = 1,000,000\n\n"
            "`!market` / `!m` — Open marketplace\n"
            "`!ma <id> <price>` — List an item\n"
            "`!mb <listing-id>` — Buy listing\n"
            "`!mr <listing-id>` — Remove listing\n"
            "`!rebirth` / `!cd` — Rebirth information\n"
            "`!trade @user` — Trade items with a player\n\n"
            "**🛒 SHOP**\n"
            "`!shop` — Open shop menu\n"
            "`!shop 1` — Nexcoin Shop *(paginated)*\n"
            "`!shop 2` — Starshard Shop\n"
            "`!buy 1 <item id>` — Buy from Nexcoin Shop\n"
            "`!buy 2 <item id>` — Buy from Starshard Shop\n"
            "`!buy daily <1–5>` — Buy daily item\n\n"
            "**📖 GUIDANCE**\n"
            "`!tutorial` — Revisit The Guide's tutorial anytime\n\n"
            "**⚙️ SETTINGS**\n"
            "`!setprefix <symbol>` — Change bot prefix\n"
            "Allowed: `!` `$` `-` `*` `?` `.`"
        )
        embed = discord.Embed(
            title="📖 NEXWORLD RPG — COMMANDS",
            description=description,
            color=GOLD)
        embed.set_footer(text="✨ Nexworld RPG • Your fate has been decided")
        embed2 = discord.Embed(
            title="📖 NEXWORLD RPG — NEW COMMANDS",
            description=(
                "**🎁 PACKS**\n"
                "`!pack` — Open the pack menu (Item Pack & Pet Pack)\n\n"
                "**⚒️ NEXFORGE**\n"
                "`!forge <id>` / `!upgrade <id>` / `!nf <id>` — Upgrade equipment with Nexite\n\n"
                "**🔎 INFO**\n"
                "`!info <name>` — View item or pet details\n"
                "`!use <id>` — Use a consumable item\n`!sellall [rarity]` — Sell all materials and drops\n`!weekend` — Check the 4x EXP weekend\n\n"
                "**🗳️ VOTING**\n"
                "`!vote` — Vote for Nexworld & earn rewards\n"
                "`!votereminder` / `!vr` — Toggle vote reminders"
            ),
            color=GOLD)
        help_view = HelpView(ctx, [embed, embed2])
        help_view.message = await ctx.send(embed=embed, view=help_view)

async def setup(bot):
    await bot.add_cog(Profile(bot))