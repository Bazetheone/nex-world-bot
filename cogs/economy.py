import discord
from discord.ext import commands
from tinydb import Query
from db import players, market_table, prefixes_table, Player, generate_item_uid
import random
import time
import os
import asyncio
from main import NC_ICON, SS_ICON

_COGS_DIR = os.path.dirname(os.path.abspath(__file__))
_STATIC_DIR = os.path.join(os.path.dirname(_COGS_DIR), 'static')

EXPLORE_ZONES = [
    {"name": "🌌 Celestial Spire of Aeloria", "img": "explore_sky.png",  "flavor": "You ascended through the clouds and discovered a magnificent ancient spire!"},
    {"name": "🔥 Infernal Forge of Ashveil",  "img": "explore_lava.png", "flavor": "You ventured into the scorching depths and found a roaring forge of molten steel!"},
]

Market = Query()

GOLD = 0xFFD700
ALLOWED_PREFIXES = ['!', '$', '-', '*', '?', '.']

ORIGINS = ["Normal", "Reincarnation", "Teleported"]
ORIGIN_WEIGHTS = [65, 25, 10]

RACES = {
    "Human":     {"rarity": "Common",    "rarity_icon": "⭐", "hp": 100, "str": 10, "mag": 10, "def": 10},
    "Halfblood": {"rarity": "Common",    "rarity_icon": "⭐", "hp": 100, "str": 10, "mag": 14, "def": 11},
    "Kobold":    {"rarity": "Common",    "rarity_icon": "⭐", "hp": 100, "str": 10, "mag": 8,  "def": 11},
    "Elf":       {"rarity": "Rare",      "rarity_icon": "💎", "hp": 120, "str": 12, "mag": 20, "def": 13},
    "Beastkin":  {"rarity": "Rare",      "rarity_icon": "💎", "hp": 140, "str": 18, "mag": 8,  "def": 15},
    "Dragon-kin":{"rarity": "Primordial","rarity_icon": "👑", "hp": 200, "str": 30, "mag": 18, "def": 30},
    "Seraphim":  {"rarity": "Primordial","rarity_icon": "👑", "hp": 200, "str": 25, "mag": 30, "def": 25},
}

ORIGIN_TEXT = {
    "Normal": "You were born into this world like any other soul. A new life, a blank slate. Your story begins now.",
    "Reincarnation": "You remember it clearly — the moment your previous life ended. But fate wasn't done with you. You've been given another chance.",
    "Teleported": "One moment you were living your normal life. The next — you were ripped from your world without warning and thrown into this one."
}

ORIGIN_ICONS = {
    "Normal": "🌱",
    "Reincarnation": "🔄",
    "Teleported": "⚡"
}

def format_num(n):
    n = int(n)
    if n >= 1_000_000_000:
        v = n / 1_000_000_000
        return f"{v:.1f}B".replace('.0B', 'B')
    if n >= 1_000_000:
        v = n / 1_000_000
        return f"{v:.1f}M".replace('.0M', 'M')
    if n >= 1_000:
        v = n / 1_000
        return f"{v:.1f}K".replace('.0K', 'K')
    return str(n)

def parse_amount(s):
    s = str(s).lower().strip().replace(',', '')
    try:
        if s.endswith('b'):
            return int(float(s[:-1]) * 1_000_000_000)
        elif s.endswith('m'):
            return int(float(s[:-1]) * 1_000_000)
        elif s.endswith('k'):
            return int(float(s[:-1]) * 1_000)
        else:
            return int(float(s))
    except (ValueError, TypeError):
        raise ValueError(f"Invalid amount: {s}")

EXPLORE_ITEMS = [
    {"name": "Slime Jelly", "rarity": "Common", "type": "material"},
    {"name": "Rusty Dagger", "rarity": "Common", "type": "weapon"},
    {"name": "Sharp Thorn", "rarity": "Common", "type": "material"},
    {"name": "Torn Fur", "rarity": "Common", "type": "material"},
    {"name": "Weak Venom Pod", "rarity": "Common", "type": "material"},
    {"name": "Luminescent Spores", "rarity": "Common", "type": "material"},
    {"name": "Ancient Bone", "rarity": "Common", "type": "material"},
    {"name": "Putrid Flesh", "rarity": "Common", "type": "material"},
    {"name": "Ectoplasm", "rarity": "Uncommon", "type": "material"},
    {"name": "Iron Ore Fragment", "rarity": "Uncommon", "type": "material"},
    {"name": "Contaminated Tooth", "rarity": "Uncommon", "type": "material"},
    {"name": "Dark Cloth", "rarity": "Uncommon", "type": "material"},
    {"name": "Fire Scale", "rarity": "Uncommon", "type": "material"},
    {"name": "Sulfuric Ash", "rarity": "Uncommon", "type": "material"},
    {"name": "Ember Core", "rarity": "Uncommon", "type": "material"},
    {"name": "Winter Pelt", "rarity": "Uncommon", "type": "material"},
]

item_counters = {}

def generate_item_id(item_type):
    prefix_map = {
        "weapon": "W",
        "head_armor": "HA",
        "body_armor": "BA",
        "pet": "P",
        "consumable": "C",
        "material": "M",
        "drop": "D",
    }
    prefix = prefix_map.get(item_type, "I")
    if prefix not in item_counters:
        item_counters[prefix] = 1
    else:
        item_counters[prefix] += 1
    return f"{prefix}{str(item_counters[prefix]).zfill(3)}"


class PvPAcceptView(discord.ui.View):
    def __init__(self, ctx, opponent):
        super().__init__(timeout=30)
        self.ctx = ctx
        self.opponent = opponent
        self.accepted = False

    @discord.ui.button(label="✅ Accept", style=discord.ButtonStyle.green)
    async def accept_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.opponent.id:
            await interaction.response.send_message("This challenge isn't for you!", ephemeral=True)
            return
        self.accepted = True
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(view=self)
        self.stop()

    @discord.ui.button(label="❌ Decline", style=discord.ButtonStyle.red)
    async def decline_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.opponent.id:
            await interaction.response.send_message("This challenge isn't for you!", ephemeral=True)
            return
        await interaction.response.edit_message(
            embed=discord.Embed(description="❌ Challenge declined.", color=0xFFD700), view=None)
        self.stop()


active_pvp_battles = set()

def calculate_damage(atk, def_stat):
    base = max(1, int(atk) - int(def_stat) // 2)
    return int(base * random.uniform(0.85, 1.15))

class PvPBattleView(discord.ui.View):
    def __init__(self, ctx, challenger, defender, cp, dp):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.challenger = challenger
        self.defender = defender
        self.cp = cp
        self.dp = dp
        self.hp = {str(challenger.id): cp['hp'], str(defender.id): dp['hp']}
        self.max_hp = {str(challenger.id): cp['hp'], str(defender.id): dp['hp']}
        self.turn_id = str(challenger.id)
        self.skill_uses = {str(challenger.id): 0, str(defender.id): 0}
        self.special_available = {str(challenger.id): True, str(defender.id): True}
        self.message = None
        self.battle_ended = False
        self.shield_hp = {str(challenger.id): 0, str(defender.id): 0}
        self.turn = 1
        active_pvp_battles.add(str(challenger.id))
        active_pvp_battles.add(str(defender.id))
        self._update_buttons()

    def stop(self):
        active_pvp_battles.discard(str(self.challenger.id))
        active_pvp_battles.discard(str(self.defender.id))
        super().stop()

    def _player_data(self, uid):
        return self.cp if uid == str(self.challenger.id) else self.dp

    def _member(self, uid):
        return self.challenger if uid == str(self.challenger.id) else self.defender

    def _other_id(self, uid):
        return str(self.defender.id) if uid == str(self.challenger.id) else str(self.challenger.id)

    def _update_buttons(self):
        from main import RACE_SKILLS, get_skill_name
        p = self._player_data(self.turn_id)
        race = p['race']
        level = p.get('level', 1)
        special = RACE_SKILLS[race]['special']
        for i in range(4):
            self.children[i].label = get_skill_name(race, i, level)
        self.children[4].label = special['name'] if level >= special['unlock_level'] else "🔒 Special"
        self.children[4].disabled = not (self.special_available[self.turn_id] and level >= special['unlock_level'])

    def get_hp_bar(self, current, maximum, length=10):
        filled = max(0, min(length, int((current / maximum) * length)))
        return f"`[{'█' * filled}{'░' * (length - filled)}]` {current:,}/{maximum:,}"

    async def get_embed(self, result_text=""):
        embed = discord.Embed(title=f"⚔️ {self.challenger.display_name} vs {self.defender.display_name}", color=GOLD)
        embed.add_field(
            name=f"👤 {self.challenger.display_name}",
            value=f"<:hp:1530891103379652749> {self.get_hp_bar(self.hp[str(self.challenger.id)], self.max_hp[str(self.challenger.id)])}",
            inline=False)
        embed.add_field(
            name=f"👤 {self.defender.display_name}",
            value=f"<:hp:1530891103379652749> {self.get_hp_bar(self.hp[str(self.defender.id)], self.max_hp[str(self.defender.id)])}",
            inline=False)
        embed.add_field(name="🔄 Turn", value=f"`{self.turn}` — {self._member(self.turn_id).mention}'s move", inline=False)
        if result_text:
            embed.add_field(name="📋 Result", value=result_text, inline=False)
        embed.set_footer(text="Nexworld RPG • PvP Duel")
        return embed

    async def _check_turn(self, interaction):
        if str(interaction.user.id) != self.turn_id:
            await interaction.response.send_message("It's not your turn!", ephemeral=True)
            return False
        return True

    async def _apply_skill(self, interaction, skill_index):
        from main import get_skill_name, get_skill_effect, RACE_SKILLS
        uid = self.turn_id
        target_id = self._other_id(uid)
        p = self._player_data(uid)
        race = p['race']
        level = p.get('level', 1)
        skill_name = get_skill_name(race, skill_index, level)
        effect = get_skill_effect(race, skill_index, level)
        from stats import scale_effect
        effect = scale_effect(effect, p.get('magic_power', 0))
        best_atk = max(p['str'], p['mag'])
        target_def = self._player_data(target_id)['def']
        self.skill_uses[uid] += 1

        if not effect or effect.get('type') == 'damage':
            mult = effect.get('dmg_mult', 1.4) if effect else 1.4
            dmg = calculate_damage(best_atk * mult, target_def)
            self.hp[target_id] = max(0, self.hp[target_id] - dmg)
            result = f"✨ **{skill_name}** dealt **{dmg:,}** damage!"
        elif effect.get('type') == 'heal':
            heal = int(self.max_hp[uid] * effect.get('heal_pct', 0.2))
            self.hp[uid] = min(self.max_hp[uid], self.hp[uid] + heal)
            result = f"✨ **{skill_name}** healed **{heal:,}** HP!"
        elif effect.get('type') == 'heal_and_damage':
            heal = int(self.max_hp[uid] * effect.get('heal_pct', 0.2))
            self.hp[uid] = min(self.max_hp[uid], self.hp[uid] + heal)
            dmg = calculate_damage(best_atk * effect.get('dmg_mult', 1.0), target_def)
            self.hp[target_id] = max(0, self.hp[target_id] - dmg)
            result = f"✨ **{skill_name}** healed **{heal:,}** HP and dealt **{dmg:,}** damage!"
        elif effect.get('type') == 'shield':
            amt = int(self.max_hp[uid] * effect.get('shield_pct', 0.2))
            self.shield_hp[uid] += amt
            result = f"✨ **{skill_name}** granted a **{amt:,}** HP shield!"
        elif effect.get('type') == 'pierce_damage':
            reduced_def = int(target_def * (1 - effect.get('def_ignore_pct', 0.3)))
            dmg = calculate_damage(best_atk * effect.get('dmg_mult', 1.8), reduced_def)
            self.hp[target_id] = max(0, self.hp[target_id] - dmg)
            result = f"✨ **{skill_name}** pierced defenses for **{dmg:,}** damage!"
        elif effect.get('type') == 'hybrid_damage':
            hybrid_atk = int(p['str'] * 1.25)
            dmg = calculate_damage(hybrid_atk * effect.get('dmg_mult', 1.5), target_def)
            self.hp[target_id] = max(0, self.hp[target_id] - dmg)
            result = f"✨ **{skill_name}** dealt **{dmg:,}** hybrid damage!"
        elif effect.get('type') == 'damage_self_cost':
            dmg = calculate_damage(best_atk * effect.get('dmg_mult', 1.8), target_def)
            self.hp[target_id] = max(0, self.hp[target_id] - dmg)
            cost = int(self.max_hp[uid] * effect.get('hp_cost_pct', 0.05))
            self.hp[uid] = max(1, self.hp[uid] - cost)
            result = f"✨ **{skill_name}** dealt **{dmg:,}** damage, costing you **{cost:,}** HP!"
        else:
            dmg = calculate_damage(best_atk * 1.4, target_def)
            self.hp[target_id] = max(0, self.hp[target_id] - dmg)
            result = f"✨ **{skill_name}** dealt **{dmg:,}** damage!"

        if not self.special_available[uid] and self.skill_uses[uid] >= 2:
            self.special_available[uid] = True

        return result

    async def _post_action(self, interaction, result):
        target_id = self._other_id(self.turn_id)
        if self.hp[target_id] <= 0:
            self.battle_ended = True
            for child in self.children:
                child.disabled = True
            await interaction.response.edit_message(embed=await self.get_embed(result), view=self)
            await self._end_battle(interaction, winner_id=self.turn_id, loser_id=target_id)
            return
        self.turn_id = target_id
        self.turn += 1
        self._update_buttons()
        await interaction.response.edit_message(embed=await self.get_embed(result), view=self)

    @discord.ui.button(label="Skill 1", style=discord.ButtonStyle.blurple, row=0)
    async def skill1(self, interaction, button):
        if not await self._check_turn(interaction) or self.battle_ended:
            return
        result = await self._apply_skill(interaction, 0)
        await self._post_action(interaction, result)

    @discord.ui.button(label="Skill 2", style=discord.ButtonStyle.blurple, row=0)
    async def skill2(self, interaction, button):
        if not await self._check_turn(interaction) or self.battle_ended:
            return
        result = await self._apply_skill(interaction, 1)
        await self._post_action(interaction, result)

    @discord.ui.button(label="Skill 3", style=discord.ButtonStyle.blurple, row=0)
    async def skill3(self, interaction, button):
        if not await self._check_turn(interaction) or self.battle_ended:
            return
        result = await self._apply_skill(interaction, 2)
        await self._post_action(interaction, result)

    @discord.ui.button(label="Skill 4", style=discord.ButtonStyle.blurple, row=1)
    async def skill4(self, interaction, button):
        if not await self._check_turn(interaction) or self.battle_ended:
            return
        result = await self._apply_skill(interaction, 3)
        await self._post_action(interaction, result)

    @discord.ui.button(label="Special", style=discord.ButtonStyle.green, row=1)
    async def special(self, interaction, button):
        if not await self._check_turn(interaction) or self.battle_ended:
            return
        from main import get_special_effect, RACE_SKILLS
        uid = self.turn_id
        target_id = self._other_id(uid)
        p = self._player_data(uid)
        race = p['race']
        level = p.get('level', 1)
        special = RACE_SKILLS[race]['special']
        if level < special['unlock_level'] or not self.special_available[uid]:
            await interaction.response.send_message("Special not ready!", ephemeral=True)
            return
        best_atk = max(p['str'], p['mag'])
        target_def = self._player_data(target_id)['def']
        sp_effect = get_special_effect(race)
        from stats import scale_effect
        sp_effect = scale_effect(sp_effect, p.get('magic_power', 0))
        self.special_available[uid] = False
        self.skill_uses[uid] = 0

        if sp_effect and sp_effect.get('type') == 'heal_and_damage':
            heal = int(self.max_hp[uid] * sp_effect.get('heal_pct', 0.3))
            self.hp[uid] = min(self.max_hp[uid], self.hp[uid] + heal)
            dmg = calculate_damage(best_atk * sp_effect.get('dmg_mult', 2.5), target_def // 2)
            self.hp[target_id] = max(0, self.hp[target_id] - dmg)
            result = f"💫 **{special['name']}** healed **{heal:,}** HP and dealt **{dmg:,}** MASSIVE damage!"
        elif sp_effect and sp_effect.get('type') == 'pierce_damage':
            reduced_def = int(target_def * (1 - sp_effect.get('def_ignore_pct', 0.5)))
            dmg = calculate_damage(best_atk * sp_effect.get('dmg_mult', 3.0), reduced_def)
            self.hp[target_id] = max(0, self.hp[target_id] - dmg)
            result = f"💫 **{special['name']}** dealt **{dmg:,}** MASSIVE piercing damage!"
        else:
            dmg = calculate_damage(best_atk * 2.5, target_def // 2)
            self.hp[target_id] = max(0, self.hp[target_id] - dmg)
            result = f"💫 **{special['name']}** dealt **{dmg:,}** MASSIVE damage!"

        await self._post_action(interaction, result)

    async def _end_battle(self, interaction, winner_id, loser_id):
        winner = self._member(winner_id)
        reward = random.randint(2000, 5000)
        wp = players.search(Player.id == winner_id)
        if wp:
            players.update({'nexcoins': wp[0].get('nexcoins', 0) + reward}, Player.id == winner_id)
        try:
            from quest_tracker import track_quest_progress
            track_quest_progress(str(self.challenger.id), 'fight', 1)
            track_quest_progress(str(self.defender.id), 'fight', 1)
            track_quest_progress(winner_id, 'fight_win', 1)
        except Exception:
            pass
        embed = discord.Embed(title="🏆 Duel Complete!", color=GOLD)
        embed.add_field(name="Winner", value=f"{winner.mention} wins {NC_ICON} `{reward:,}` Nexcoins!", inline=False)
        embed.set_footer(text="Nexworld RPG • Fight again with !fight")
        await interaction.followup.send(embed=embed)
        self.stop()

    async def on_timeout(self):
        active_pvp_battles.discard(str(self.challenger.id))
        active_pvp_battles.discard(str(self.defender.id))
        if self.message and not self.battle_ended:
            try:
                for child in self.children:
                    child.disabled = True
                await self.message.edit(
                    embed=discord.Embed(title="⏰ Duel Timed Out!", description="Nobody acted in time.", color=GOLD),
                    view=self)
            except Exception:
                pass


class Economy(commands.Cog, name="Economy"):
    def __init__(self, bot):
        self.bot = bot
        self.bot.loop.create_task(self._vote_reminder_loop())

    async def _vote_reminder_loop(self):
        await self.bot.wait_until_ready()
        while not self.bot.is_closed():
            await asyncio.sleep(600)
            try:
                now = time.time()
                for p in players.all():
                    if not p.get('vote_reminder_enabled', False):
                        continue
                    last_vote = p.get('last_vote', 0)
                    if last_vote == 0:
                        continue
                    if now - last_vote < 43200:
                        continue
                    if p.get('vote_reminder_sent', False):
                        continue
                    try:
                        user = self.bot.get_user(int(p['id']))
                        if user:
                            embed = discord.Embed(
                                title="🗳️ You can vote again!",
                                description="Your vote cooldown has reset — vote now to keep your streak alive!",
                                color=GOLD)
                            embed.add_field(name="Vote Link", value="[Click here to vote!](https://top.gg/bot/1511469836578848880/vote)", inline=False)
                            await user.send(embed=embed)
                            players.update({'vote_reminder_sent': True}, Player.id == p['id'])
                    except Exception:
                        pass
            except Exception:
                pass

    @commands.command(name="start")
    async def start(self, ctx):
        user_id = str(ctx.author.id)
        if players.search(Player.id == user_id):
            embed = discord.Embed(
                title="⚠️ Already Registered",
                description="You have already begun your journey!\nUse **!profile** to view your stats.",
                color=GOLD)
            embed.set_footer(text="Nexworld RPG • Your fate has been decided")
            await ctx.send(embed=embed)
            return

        from main import RACE_POOL_NORMAL, RACE_POOL_REINCARNATION, RACE_POOL_TELEPORTED
        origin = random.choices(ORIGINS, weights=ORIGIN_WEIGHTS, k=1)[0]

        if origin == "Reincarnation":
            race_name = random.choice(RACE_POOL_REINCARNATION)
        elif origin == "Teleported":
            race_name = random.choice(RACE_POOL_TELEPORTED)
        else:
            race_name = random.choice(RACE_POOL_NORMAL)

        stats = RACES[race_name]

        players.insert({
            "id": user_id,
            "name": ctx.author.name,
            "race": race_name,
            "origin": origin,
            "hp": stats["hp"],
            "str": stats["str"],
            "mag": stats["mag"],
            "def": stats["def"],
            "nexcoins": 1500,
            "starshards": 0,
            "votes": 0,
            "vote_streak": 0,
            "last_vote": 0,
            "level": 1,
            "exp": 0,
            "unspent_points": 0,
            "last_daily": 0,
            "last_hourly": 0,
            "last_explore": 0,
            "current_arc": 1,
            "current_enemy": 1,
            "inventory": [],
            "equipped": {
                "weapon": None,
                "head_armor": None,
                "body_armor": None,
                "pet": None
            },
            "rebirths": 0,
            "rebirth_bonus": 0,
            "banned": False,
            "ban_expiry": None,
            "guild_rank": "F",
            "guild_rep": 0,
            "clan_coins": 0,
            "active_quests": [],
            "quest_board": [],
            "quest_board_refreshed": 0,
            "last_gather": 0,
        })

        embed = discord.Embed(
            title="✨ A New Soul Enters Nexworld ✨",
            description=f"*{ORIGIN_TEXT[origin]}*",
            color=GOLD)
        embed.add_field(
            name="━━━━━━━━━━━━━━━━━━━━━━",
            value=f"{ORIGIN_ICONS[origin]} **Origin:** {origin}\n{stats['rarity_icon']} **Race:** {race_name} `{stats['rarity']}`",
            inline=False)
        embed.add_field(name="<:hp:1530891103379652749> HP", value=f"`{stats['hp']}`", inline=True)
        embed.add_field(name="<:str:1533458366070784000> STR", value=f"`{stats['str']}`", inline=True)
        embed.add_field(name="<:magic:1533459066897301514> MAG", value=f"`{stats['mag']}`", inline=True)
        embed.add_field(name="<:def:1530891180173295738> DEF", value=f"`{stats['def']}`", inline=True)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.add_field(name=f"{NC_ICON} Nexcoins", value="`1,500`", inline=True)
        embed.add_field(name=f"{SS_ICON} Starshards", value="`0`", inline=True)
        embed.set_thumbnail(url=ctx.author.display_avatar.url)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="daily")
    async def daily(self, ctx):
        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet! Use `!start`", color=GOLD))
            return
        p = p[0]
        if p.get('banned', False):
            await ctx.send(embed=discord.Embed(description="❌ You are banned from Nexworld!", color=GOLD))
            return

        now = time.time()
        if now - p.get('last_daily', 0) < 86400:
            remaining = 86400 - (now - p.get('last_daily', 0))
            h = int(remaining // 3600)
            m = int((remaining % 3600) // 60)
            await ctx.send(embed=discord.Embed(
                title="⏰ Daily Already Claimed",
                description=f"Come back in **{h}h {m}m**!",
                color=GOLD))
            return

        reward_nc = random.randint(7000, 15000)
        reward_exp = random.randint(700, 1200)
        new_coins = p.get('nexcoins', 0) + reward_nc
        new_exp = p.get('exp', 0) + reward_exp
        players.update({'nexcoins': new_coins, 'exp': new_exp, 'last_daily': now}, Player.id == user_id)

        embed = discord.Embed(title="<:daily:1533458477869961396> Daily Reward!", color=GOLD)
        embed.add_field(name=f"{NC_ICON} Nexcoins", value=f"`+{reward_nc:,}`", inline=True)
        embed.add_field(name="⭐ EXP", value=f"`+{reward_exp:,}`", inline=True)
        embed.add_field(name=f"{NC_ICON} New Balance", value=f"`{new_coins:,}`", inline=False)
        embed.set_footer(text="Nexworld RPG • Come back tomorrow!")
        await ctx.send(embed=embed)

    @commands.command(name="hourly", aliases=["hr"])
    async def hourly(self, ctx):
        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet! Use `!start`", color=GOLD))
            return
        p = p[0]
        if p.get('banned', False):
            await ctx.send(embed=discord.Embed(description="❌ You are banned from Nexworld!", color=GOLD))
            return
        now = time.time()
        if now - p.get('last_hourly', 0) < 3600:
            remaining = 3600 - (now - p.get('last_hourly', 0))
            m = int(remaining // 60)
            s = int(remaining % 60)
            await ctx.send(embed=discord.Embed(
                title="⏰ Hourly Already Claimed",
                description=f"Come back in **{m}m {s}s**!",
                color=GOLD))
            return
        reward_nc = random.randint(1000, 3000)
        reward_exp = random.randint(300, 500)
        new_coins = p.get('nexcoins', 0) + reward_nc
        new_exp = p.get('exp', 0) + reward_exp
        players.update({'nexcoins': new_coins, 'exp': new_exp, 'last_hourly': now}, Player.id == user_id)
        try:
            from quest_tracker import track_quest_progress
            track_quest_progress(user_id, 'hourly', 1)
        except Exception:
            pass
        embed = discord.Embed(title="⏰ Hourly Reward!", color=GOLD)
        embed.add_field(name=f"{NC_ICON} Nexcoins", value=f"`+{reward_nc:,}`", inline=True)
        embed.add_field(name="⭐ EXP", value=f"`+{reward_exp:,}`", inline=True)
        embed.add_field(name=f"{NC_ICON} New Balance", value=f"`{new_coins:,}`", inline=False)
        embed.set_footer(text="Nexworld RPG • Come back in an hour!")
        await ctx.send(embed=embed)

    @commands.command(name="fight")
    async def fight(self, ctx, opponent: discord.Member = None):
        if not opponent:
            await ctx.send(embed=discord.Embed(
                description="Usage: `!fight @user`",
                color=GOLD))
            return
        if opponent.bot or opponent.id == ctx.author.id:
            await ctx.send(embed=discord.Embed(
                description="❌ Invalid opponent!",
                color=GOLD))
            return

        if str(ctx.author.id) in active_pvp_battles:
            await ctx.send(embed=discord.Embed(
                description="❌ You're already in a duel! Finish your current fight first.",
                color=GOLD))
            return

        if str(opponent.id) in active_pvp_battles:
            await ctx.send(embed=discord.Embed(
                description=f"❌ {opponent.display_name} is already in a duel! Try again later.",
                color=GOLD))
            return

        challenger_id = str(ctx.author.id)
        defender_id = str(opponent.id)

        cp = players.search(Player.id == challenger_id)
        dp = players.search(Player.id == defender_id)
        if not cp:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet! Use `!start`", color=GOLD))
            return
        if not dp:
            await ctx.send(embed=discord.Embed(description="❌ That player hasn't started yet!", color=GOLD))
            return
        cp, dp = cp[0], dp[0]
        if cp.get('banned', False) or dp.get('banned', False):
            await ctx.send(embed=discord.Embed(description="❌ One of the players is banned!", color=GOLD))
            return

        accept_view = PvPAcceptView(ctx, opponent)
        challenge_embed = discord.Embed(
            title="⚔️ PvP Challenge!",
            description=f"{ctx.author.mention} challenges {opponent.mention} to a duel!\n\n{opponent.mention}, do you accept?",
            color=GOLD)
        challenge_embed.set_footer(text="30 seconds to respond")
        await ctx.send(embed=challenge_embed, view=accept_view)
        await accept_view.wait()

        if not accept_view.accepted:
            await ctx.send(embed=discord.Embed(
                description=f"❌ **{opponent.display_name}** declined the challenge.",
                color=GOLD))
            return

        cp = players.search(Player.id == challenger_id)[0]
        dp = players.search(Player.id == defender_id)[0]

        from stats import build_battle_player
        battle_view = PvPBattleView(ctx, ctx.author, opponent, build_battle_player(cp), build_battle_player(dp))
        embed = await battle_view.get_embed()
        msg = await ctx.send(embed=embed, view=battle_view)
        battle_view.message = msg

    @commands.command(name="explore", aliases=["e"])
    async def explore(self, ctx):
        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet! Use `!start`", color=GOLD))
            return
        p = p[0]
        if p.get('banned', False):
            await ctx.send(embed=discord.Embed(description="❌ You are banned from Nexworld!", color=GOLD))
            return

        now = time.time()
        if now - p.get('last_explore', 0) < 3600:
            remaining = 3600 - (now - p.get('last_explore', 0))
            m = int(remaining // 60)
            s = int(remaining % 60)
            await ctx.send(embed=discord.Embed(
                title="⏰ Already Explored",
                description=f"Explore again in **{m}m {s}s**!",
                color=GOLD))
            return

        coins_gain = random.randint(500, 4500)
        exp_gain = random.randint(20, 80)
        if time.time() < p.get('buff_exp_boost_until', 0):
            exp_gain = int(exp_gain * p.get('buff_exp_boost_mult', 2.0))
        from stats import weekend_exp_multiplier
        exp_gain = int(exp_gain * weekend_exp_multiplier())
        luck_active = time.time() < p.get('buff_luck_until', 0)
        if luck_active:
            rarity_weights = {'Common': 2, 'Uncommon': 5, 'Rare': 8, 'Epic': 5, 'Legendary': 3}
            item = random.choices(EXPLORE_ITEMS, weights=[rarity_weights.get(i['rarity'], 2) for i in EXPLORE_ITEMS])[0]
        else:
            item = random.choice(EXPLORE_ITEMS)

        all_items = players.search(Player.id == user_id)[0].get('inventory', [])
        existing_ids = [i.get('uid', '') for i in all_items]
        counter = len([i for i in existing_ids if i.startswith('M')]) + 1
        uid = generate_item_uid()

        new_item = {
            'uid': uid,
            'name': item['name'],
            'rarity': item['rarity'],
            'type': item['type']
        }

        new_inv = all_items + [new_item]

        current_exp = p.get('exp', 0) + exp_gain
        current_level = p.get('level', 1)
        hp = p.get('hp', 100)
        str_ = p.get('str', 10)
        mag = p.get('mag', 10)
        def_ = p.get('def', 10)
        leveled_up = False
        old_level = current_level

        from main import exp_required, get_points_for_level
        points_gained = 0
        while current_exp >= exp_required(current_level):
            current_exp -= exp_required(current_level)
            current_level += 1
            points_gained += get_points_for_level(current_level)
            leveled_up = True

        try:
            from cogs.shop import get_equipped_pet_passive, get_passive_value
        except ImportError:
            get_equipped_pet_passive = lambda p: (None, None)
            get_passive_value = lambda n, k=None: 0.0
        passive_name, _ = get_equipped_pet_passive(p)
        if passive_name in ('Gold Finder I', 'Gold Finder II', 'Treasure Hunter'):
            coins_gain = int(coins_gain * (1 + get_passive_value(passive_name, '%')))
        new_coins = p.get('nexcoins', 0) + coins_gain

        current_unspent = p.get('unspent_points', 0) + points_gained
        players.update({
            'last_explore': now,
            'inventory': new_inv,
            'exp': current_exp,
            'level': current_level,
            'nexcoins': new_coins,
            'unspent_points': current_unspent
        }, Player.id == user_id)
        try:
            from quest_tracker import track_quest_progress
            track_quest_progress(user_id, 'explore', 1)
        except Exception:
            pass

        zone = random.choice(EXPLORE_ZONES)
        embed = discord.Embed(
            title=f"🗺️ {zone['name']}",
            description=zone['flavor'],
            color=GOLD)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.add_field(name="🎁 Item Found", value=f"**{item['name']}** `{item['rarity']}`\nID: `{uid}`", inline=False)
        embed.add_field(name=f"{NC_ICON} Nexcoins", value=f"`+{coins_gain:,}`", inline=True)
        embed.add_field(name="<:exp:1530891250486611968> EXP", value=f"`+{format_num(exp_gain)}`", inline=True)
        if leveled_up:
            embed.add_field(name="<:lvlup:1530891482892992702> LEVEL UP!", value=f"**{old_level} → {current_level}**\nGiven `{points_gained}` points to assign! Use `points` / `assign`.", inline=False)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.add_field(name="⏰ Cooldown", value="Explore again in **1 hour**!", inline=False)
        embed.set_thumbnail(url=ctx.author.display_avatar.url)
        img_path = os.path.join(_STATIC_DIR, zone['img'])
        if os.path.exists(img_path):
            file = discord.File(img_path, filename=zone['img'])
            embed.set_image(url=f"attachment://{zone['img']}")
            embed.set_footer(text="Nexworld RPG • Your fate has been decided")
            await ctx.send(embed=embed, file=file)
        else:
            embed.set_footer(text="Nexworld RPG • Your fate has been decided")
            await ctx.send(embed=embed)

    @commands.command(name="votereminder", aliases=["vr"])
    async def votereminder(self, ctx):
        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return
        p = p[0]
        current = p.get('vote_reminder_enabled', False)
        new_val = not current
        players.update({'vote_reminder_enabled': new_val}, Player.id == user_id)
        state = "✅ **ON**" if new_val else "❌ **OFF**"
        await ctx.send(embed=discord.Embed(description=f"🗳️ Vote reminders are now {state}", color=GOLD))

    @commands.command(name="vote")
    async def vote(self, ctx):
        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return
        p = p[0]
        streak = p.get('vote_streak', 0)
        total_votes = p.get('votes', 0)
        last_vote = p.get('last_vote', 0)
        now = time.time()
        streak_rewards = {1: 25000, 2: 30000, 3: 35000, 4: 40000, 5: 45000, 6: 50000}
        next_streak = streak + 1 if (now - last_vote <= 129600) else 1
        next_reward = streak_rewards.get(next_streak, 60000)

        remaining = 43200 - (now - last_vote)
        if remaining > 0:
            h, rem = divmod(int(remaining), 3600)
            m = rem // 60
            can_vote = f"⏳ Available in {h}h {m}m"
        else:
            can_vote = "✅ You can vote now!"

        embed = discord.Embed(title="🗳️ Vote for Nexworld!", color=GOLD)
        embed.add_field(name="Vote Link", value="[Click here to vote!](https://top.gg/bot/1511469836578848880/vote)", inline=False)
        embed.add_field(name="Status", value=can_vote, inline=False)
        embed.add_field(name="Next Reward", value=f"{NC_ICON} **{next_reward:,} Nexcoins**\n{SS_ICON} **10 Starshards** (40% chance)\n🎟️ **Raid Pass** every 2 votes", inline=False)
        embed.add_field(name="🔥 Streak Ladder", value="x1: 25,000\nx2: 30,000\nx3: 35,000\nx4: 40,000\nx5: 45,000\nx6: 50,000\nx7+: 60,000", inline=False)
        embed.add_field(name="📊 Your Stats", value=f"Total Votes: `{total_votes}` • Current Streak: `x{streak}`", inline=False)
        embed.add_field(name="🔔 Reminders", value=f"Use `!votereminder` to toggle DM reminders when your cooldown resets.", inline=False)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="pay")
    async def pay(self, ctx, member: discord.Member = None, amount: str = None):
        if not member or amount is None:
            await ctx.send(embed=discord.Embed(description="Usage: `!pay @user <amount>`\nShortcuts: `10k` = 10,000 • `1m` = 1,000,000", color=GOLD))
            return
        if member.id == ctx.author.id:
            await ctx.send(embed=discord.Embed(description="❌ Can't pay yourself!", color=GOLD))
            return

        try:
            amount_int = parse_amount(amount)
        except ValueError:
            await ctx.send(embed=discord.Embed(description="❌ Invalid amount! Use numbers like `1000`, `10k`, or `1m`.", color=GOLD))
            return

        if amount_int <= 0:
            await ctx.send(embed=discord.Embed(description="❌ Amount must be greater than 0!", color=GOLD))
            return

        user_id = str(ctx.author.id)
        target_id = str(member.id)

        sender_data = players.search(Player.id == user_id)
        target_data = players.search(Player.id == target_id)

        if not sender_data:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return
        if not target_data:
            await ctx.send(embed=discord.Embed(description="❌ That player hasn't started yet!", color=GOLD))
            return

        sender = sender_data[0]
        target = target_data[0]

        if sender.get('nexcoins', 0) < amount_int:
            await ctx.send(embed=discord.Embed(
                description=f"❌ Not enough Nexcoins!\nYour balance: `{sender.get('nexcoins', 0):,}`",
                color=GOLD))
            return

        sender_new = sender.get('nexcoins', 0) - amount_int
        target_new = target.get('nexcoins', 0) + amount_int

        players.update({'nexcoins': sender_new}, Player.id == user_id)
        players.update({'nexcoins': target_new}, Player.id == target_id)

        embed = discord.Embed(title=f"{NC_ICON} Payment Sent!", color=GOLD)
        embed.add_field(name="Amount", value=f"{NC_ICON} `{amount_int:,}` → {member.mention}", inline=False)
        embed.add_field(name="Your Balance", value=f"`{sender_new:,}`", inline=True)
        embed.add_field(name=f"{member.name}'s Balance", value=f"`{target_new:,}`", inline=True)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="payss")
    async def payss(self, ctx, member: discord.Member = None, amount: int = None):
        if not member or amount is None:
            await ctx.send(embed=discord.Embed(description="Usage: `!payss @user <amount>`", color=GOLD))
            return
        if member.id == ctx.author.id:
            await ctx.send(embed=discord.Embed(description="❌ Can't pay yourself!", color=GOLD))
            return

        user_id = str(ctx.author.id)
        target_id = str(member.id)

        sender_data = players.search(Player.id == user_id)
        target_data = players.search(Player.id == target_id)

        if not sender_data:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return
        if not target_data:
            await ctx.send(embed=discord.Embed(description="❌ That player hasn't started yet!", color=GOLD))
            return

        sender = sender_data[0]
        target = target_data[0]

        if amount <= 0:
            await ctx.send(embed=discord.Embed(description="❌ Amount must be greater than 0!", color=GOLD))
            return
        if sender.get('starshards', 0) < amount:
            await ctx.send(embed=discord.Embed(
                description=f"❌ Not enough Starshards!\nYour balance: `{sender.get('starshards', 0):,}`",
                color=GOLD))
            return

        sender_new = sender.get('starshards', 0) - amount
        target_new = target.get('starshards', 0) + amount

        players.update({'starshards': sender_new}, Player.id == user_id)
        players.update({'starshards': target_new}, Player.id == target_id)

        embed = discord.Embed(title=f"{SS_ICON} Starshards Sent!", color=GOLD)
        embed.add_field(name="Amount", value=f"{SS_ICON} `{amount:,}` → {member.mention}", inline=False)
        embed.add_field(name="Your Balance", value=f"`{sender_new:,}`", inline=True)
        embed.add_field(name=f"{member.name}'s Balance", value=f"`{target_new:,}`", inline=True)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="market")
    async def market(self, ctx):
        listings = sorted(market_table.all(), key=lambda x: x.get('price', 0))
        embed = discord.Embed(title="🏪 Nexworld Market", color=GOLD)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        if not listings:
            embed.add_field(name="Empty", value="No listings!\nUse `!ma <item id> <price>` to list items.", inline=False)
        else:
            for l in listings[:10]:
                embed.add_field(
                    name=f"(`{l['listing_id']}`) {l['item_name']} — `{l['rarity']}`",
                    value=f"Price: `{l['price']:,}` Nexcoins • Seller: {l['seller_name']}",
                    inline=False)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.add_field(name="Commands", value="`!mb <id>` — Buy\n`!ma <item id> <price>` — List\n`!mr <listing id>` — Remove", inline=False)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="marketadd", aliases=["ma"])
    async def marketadd(self, ctx, item_uid: str = None, price: int = None):
        if not item_uid or price is None:
            await ctx.send(embed=discord.Embed(description="Usage: `!ma <item id> <price>`", color=GOLD))
            return

        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return

        p = p[0]
        inventory = p.get('inventory', [])
        item_uid = str(item_uid).strip().strip('()')
        item = next((i for i in inventory if str(i.get('uid')) == item_uid), None)

        if not item:
            await ctx.send(embed=discord.Embed(description=f"❌ Item `{item_uid}` not found!", color=GOLD))
            return
        if price <= 0:
            await ctx.send(embed=discord.Embed(description="❌ Price must be greater than 0!", color=GOLD))
            return

        all_listings = market_table.all()
        listing_num = len(all_listings) + 1
        listing_id = f"L{str(listing_num).zfill(3)}"

        market_table.insert({
            'listing_id': listing_id,
            'seller_id': user_id,
            'seller_name': ctx.author.name,
            'item_uid': item_uid,
            'item_name': item['name'],
            'rarity': item['rarity'],
            'price': price
        })

        new_inv = [i for i in inventory if i['uid'] != item_uid]
        players.update({'inventory': new_inv}, Player.id == user_id)

        embed = discord.Embed(
            title="✅ Item Listed!",
            description=f"**{item['name']}** listed for `{price:,}` Nexcoins!\nListing ID: `{listing_id}`",
            color=GOLD)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="marketremove", aliases=["mr"])
    async def marketremove(self, ctx, listing_id: str = None):
        if not listing_id:
            await ctx.send(embed=discord.Embed(description="Usage: `!mr <listing id>`", color=GOLD))
            return

        user_id = str(ctx.author.id)
        listing = market_table.search(Market.listing_id == listing_id)

        if not listing:
            await ctx.send(embed=discord.Embed(description=f"❌ Listing `{listing_id}` not found!", color=GOLD))
            return

        listing = listing[0]
        if listing['seller_id'] != user_id:
            await ctx.send(embed=discord.Embed(description="❌ You can only remove your own listings!", color=GOLD))
            return

        p = players.search(Player.id == user_id)
        if p:
            inv = p[0].get('inventory', [])
            inv.append({
                'uid': listing['item_uid'],
                'name': listing['item_name'],
                'rarity': listing['rarity'],
                'type': 'returned'
            })
            players.update({'inventory': inv}, Player.id == user_id)

        market_table.remove(Market.listing_id == listing_id)
        await ctx.send(embed=discord.Embed(
            title="✅ Listing Removed!",
            description=f"**{listing['item_name']}** returned to inventory!",
            color=GOLD))

    @commands.command(name="marketbuy", aliases=["mb"])
    async def marketbuy(self, ctx, listing_id: str = None):
        if not listing_id:
            await ctx.send(embed=discord.Embed(description="Usage: `!mb <listing id>`", color=GOLD))
            return

        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return

        p = p[0]
        listing = market_table.search(Market.listing_id == listing_id)

        if not listing:
            await ctx.send(embed=discord.Embed(description=f"❌ Listing `{listing_id}` not found!", color=GOLD))
            return

        listing = listing[0]
        if listing['seller_id'] == user_id:
            await ctx.send(embed=discord.Embed(description="❌ Can't buy your own listing!", color=GOLD))
            return
        if p.get('nexcoins', 0) < listing['price']:
            await ctx.send(embed=discord.Embed(
                description=f"❌ Not enough Nexcoins!\nPrice: `{listing['price']:,}` • Balance: `{p.get('nexcoins', 0):,}`",
                color=GOLD))
            return

        buyer_new = p.get('nexcoins', 0) - listing['price']
        players.update({'nexcoins': buyer_new}, Player.id == user_id)

        seller = players.search(Player.id == listing['seller_id'])
        if seller:
            seller_new = seller[0].get('nexcoins', 0) + listing['price']
            players.update({'nexcoins': seller_new}, Player.id == listing['seller_id'])

        inv = p.get('inventory', [])
        inv.append({
            'uid': listing['item_uid'],
            'name': listing['item_name'],
            'rarity': listing['rarity'],
            'type': 'purchased'
        })
        players.update({'inventory': inv}, Player.id == user_id)
        market_table.remove(Market.listing_id == listing_id)

        embed = discord.Embed(
            title="✅ Purchase Successful!",
            description=f"Bought **{listing['item_name']}** for `{listing['price']:,}` Nexcoins!",
            color=GOLD)
        embed.add_field(name=f"{NC_ICON} New Balance", value=f"`{buyer_new:,}`", inline=False)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="use")
    async def use(self, ctx, item_uid: str = None):
        if not item_uid:
            await ctx.send(embed=discord.Embed(description="Usage: `!use <item id>`", color=GOLD))
            return

        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return

        p = p[0]
        inventory = p.get('inventory', [])
        item_uid = str(item_uid).strip().strip('()')
        item = next((i for i in inventory if str(i.get('uid')) == item_uid), None)

        if not item:
            await ctx.send(embed=discord.Embed(description=f"❌ Item `{item_uid}` not found!", color=GOLD))
            return

        if item['name'] == 'Race Reroll Token':
            from main import RACE_POOL_REROLL
            new_race = random.choice(RACE_POOL_REROLL)
            stats = RACES[new_race]
            unspent = p.get('unspent_points', 0)

            total_returned = (
                max(0, p.get('str', 0) - stats['str']) +
                max(0, p.get('mag', 0) - stats['mag']) +
                max(0, p.get('def', 0) - stats['def']) +
                max(0, p.get('hp', 0) - stats['hp'])
            )

            new_inv = [i for i in inventory if i['uid'] != item_uid]
            players.update({
                'race': new_race,
                'hp': stats['hp'],
                'str': stats['str'],
                'mag': stats['mag'],
                'def': stats['def'],
                'unspent_points': unspent + total_returned,
                'inventory': new_inv
            }, Player.id == user_id)

            embed = discord.Embed(title="🎲 Race Rerolled!", description=f"New race: **{new_race}** `{stats['rarity']}`!", color=GOLD)
            embed.add_field(name="<:hp:1530891103379652749> HP", value=f"`{stats['hp']}`", inline=True)
            embed.add_field(name="<:str:1533458366070784000> STR", value=f"`{stats['str']}`", inline=True)
            embed.add_field(name="<:magic:1533459066897301514> MAG", value=f"`{stats['mag']}`", inline=True)
            embed.add_field(name="<:def:1530891180173295738> DEF", value=f"`{stats['def']}`", inline=True)
            if total_returned > 0:
                embed.add_field(name="💡 Points Returned", value=f"`{total_returned}` back to unspent!", inline=False)
            embed.set_footer(text="Nexworld RPG • Your fate has been decided")
            await ctx.send(embed=embed)
        elif item['name'] == 'Stat Reroll Ticket':
            race_base = RACES.get(p['race'], RACES['Human'])
            rebirth_mult = 1 + (p.get('rebirth_bonus', 0) / 100)

            gear_bonus = {'hp': 0, 'str': 0, 'mag': 0, 'def': 0}
            for slot_item in p.get('equipped', {}).values():
                if slot_item:
                    for stat, val in slot_item.get('stats', {}).items():
                        if stat in gear_bonus:
                            gear_bonus[stat] += val

            true_hp = int(race_base['hp'] * rebirth_mult) + gear_bonus['hp']
            true_str = int(race_base['str'] * rebirth_mult) + gear_bonus['str']
            true_mag = int(race_base['mag'] * rebirth_mult) + gear_bonus['mag']
            true_def = int(race_base['def'] * rebirth_mult) + gear_bonus['def']

            refund = (
                max(0, p.get('hp', 0) - true_hp) +
                max(0, p.get('str', 0) - true_str) +
                max(0, p.get('mag', 0) - true_mag) +
                max(0, p.get('def', 0) - true_def)
            )

            new_inv = [i for i in inventory if i['uid'] != item_uid]
            new_unspent = p.get('unspent_points', 0) + refund

            players.update({
                'hp': true_hp,
                'str': true_str,
                'mag': true_mag,
                'def': true_def,
                'unspent_points': new_unspent,
                'inventory': new_inv
            }, Player.id == user_id)

            embed = discord.Embed(title="🔄 Stats Reset!", color=GOLD)
            embed.add_field(name="Refunded Points", value=f"`{refund:,}` returned to your unspent pool!", inline=False)
            embed.add_field(name="New Base Stats", value=f"❤️ `{true_hp:,}` • ⚔️ `{true_str:,}` • ✨ `{true_mag:,}` • 🛡️ `{true_def:,}`", inline=False)
            embed.add_field(name="💡 Tip", value="Use `!points` to check your balance and `!assign <stat> <amount>` to reallocate!", inline=False)
            embed.set_footer(text="Nexworld RPG • Your fate has been decided")
            await ctx.send(embed=embed)

        elif item['type'] == 'consumable':
            await ctx.send(embed=discord.Embed(
                description=f"💊 **{item['name']}** — Use this during battle for its effect!",
                color=GOLD))
        else:
            await ctx.send(embed=discord.Embed(
                description=f"**{item['name']}** `{item['rarity']}` — Use `!ie {item_uid}` to equip it!",
                color=GOLD))

    @commands.command(name="itemequip", aliases=["ie"])
    async def itemequip(self, ctx, item_uid: str = None):
        if not item_uid:
            await ctx.send(embed=discord.Embed(description="Usage: `!ie <item id>`", color=GOLD))
            return

        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return

        p = p[0]
        inventory = p.get('inventory', [])
        item_uid = str(item_uid).strip().strip('()')
        item = next((i for i in inventory if str(i.get('uid')) == item_uid), None)

        if not item:
            await ctx.send(embed=discord.Embed(description=f"❌ Item `{item_uid}` not found!", color=GOLD))
            return

        item_type = item.get('type', 'material')
        equipped = p.get('equipped', {"weapon": None, "head_armor": None, "body_armor": None, "pet": None})

        slot_map = {
            'weapon': 'weapon',
            'armor': 'body_armor',
            'head_armor': 'head_armor',
            'body_armor': 'body_armor',
            'pet': 'pet',
            'item': 'pet',
        }

        if item_type not in slot_map:
            await ctx.send(embed=discord.Embed(
                description=f"❌ **{item['name']}** cannot be equipped!",
                color=GOLD))
            return

        slot = slot_map[item_type]
        old_item = equipped.get(slot)

        from stats import derive_item_pct
        from cogs.shop import get_affinity_multiplier, RACE_AFFINITY

        hp = p.get('hp', 100)
        str_ = p.get('str', 10)
        mag = p.get('mag', 10)
        def_ = p.get('def', 10)
        if old_item and not old_item.get('pct_mode'):
            for stat, val in old_item.get('stats', {}).items():
                if stat == 'hp':  hp   = max(1, hp   - val)
                if stat == 'str': str_ = max(1, str_ - val)
                if stat == 'mag': mag  = max(1, mag  - val)
                if stat == 'def': def_ = max(1, def_ - val)

        affinity_mult = get_affinity_multiplier(item['name'], p.get('race'))
        pct = derive_item_pct(item, is_pet=(slot == 'pet'))
        stat_lines = []
        for stat, val in pct.items():
            label = "Magic Power" if stat == 'mag' else stat.upper()
            stat_lines.append(f"+{val * affinity_mult:.1f}% {label}")

        affinity_note = None
        item_race = RACE_AFFINITY.get(item['name'])
        if item_race:
            if affinity_mult > 1.0:
                affinity_note = f"✨ **{item_race} Affinity Match!** +10% bonus applied."
            elif affinity_mult < 1.0:
                affinity_note = f"⚠️ Off-race item ({item_race} affinity). Only 90% effectiveness applied."

        equipped[slot] = {
            'uid': item['uid'],
            'name': item['name'],
            'rarity': item['rarity'],
            'stats': item.get('stats', {}),
            'pct_mode': True,
            'pct': item.get('pct'),
            'upgrade_level': item.get('upgrade_level', 1),
        }

        players.update({
            'equipped': equipped,
            'hp': hp, 'str': str_, 'mag': mag, 'def': def_
        }, Player.id == user_id)

        embed = discord.Embed(
            title="✅ Item Equipped!",
            description=f"**{item['name']}** `{item['rarity']}` equipped!",
            color=GOLD)
        if stat_lines:
            embed.add_field(name="Stats Applied", value="\n".join(stat_lines), inline=False)
        if affinity_note:
            embed.add_field(name="Race Affinity", value=affinity_note, inline=False)
        if old_item:
            embed.add_field(name="Replaced", value=f"`{old_item['name']}`", inline=False)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="itemunequip", aliases=["iue"])
    async def itemunequip(self, ctx, slot: str = None):
        valid_slots = ['weapon', 'head_armor', 'body_armor', 'pet']
        if not slot or slot.lower() not in valid_slots:
            await ctx.send(embed=discord.Embed(
                description=f"Usage: `!iue <slot>`\nSlots: `weapon`, `head_armor`, `body_armor`, `pet`",
                color=GOLD))
            return

        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return

        p = p[0]
        equipped = p.get('equipped', {"weapon": None, "head_armor": None, "body_armor": None, "pet": None})

        if not equipped.get(slot):
            await ctx.send(embed=discord.Embed(description=f"❌ Nothing equipped in `{slot}` slot!", color=GOLD))
            return

        item = equipped[slot]
        equipped[slot] = None

        hp   = p.get('hp',  100)
        str_ = p.get('str', 10)
        mag  = p.get('mag', 10)
        def_ = p.get('def', 10)
        for stat, val in ({} if item.get('pct_mode') else item.get('stats', {})).items():
            if stat == 'hp':  hp   = max(1, hp   - val)
            if stat == 'str': str_ = max(1, str_ - val)
            if stat == 'mag': mag  = max(1, mag  - val)
            if stat == 'def': def_ = max(1, def_ - val)

        players.update({
            'equipped': equipped,
            'hp': hp, 'str': str_, 'mag': mag, 'def': def_
        }, Player.id == user_id)

        await ctx.send(embed=discord.Embed(
            title="✅ Item Unequipped!",
            description=f"**{item['name']}** removed from `{slot}` slot!\nStat bonuses removed.",
            color=GOLD))

    @commands.command(name="equipped")
    async def equipped(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        user_id = str(member.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ Player not found!", color=GOLD))
            return

        p = p[0]
        equipped = p.get('equipped', {"weapon": None, "head_armor": None, "body_armor": None, "pet": None})

        embed = discord.Embed(title=f"⚔️ {member.name}'s Equipped Items", color=GOLD)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)

        slots = {
            "weapon": "⚔️ Weapon",
            "head_armor": "🪖 Head Armor",
            "body_armor": "🛡️ Body Armor",
            "pet": "🐾 Pet"
        }

        for slot_key, slot_name in slots.items():
            item = equipped.get(slot_key)
            if item:
                embed.add_field(
                    name=slot_name,
                    value=f"**{item['name']}** `{item['rarity']}`\nID: `{item['uid']}`",
                    inline=False)
            else:
                embed.add_field(name=slot_name, value="`None`", inline=False)

        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="rebirth")
    async def rebirth(self, ctx):
        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return

        p = p[0]
        if p.get('level', 1) < 1000:
            await ctx.send(embed=discord.Embed(
                description=f"❌ Need level **1000** to rebirth!\nCurrent: `{p.get('level', 1)}`",
                color=GOLD))
            return

        class RebirthView(discord.ui.View):
            def __init__(self):
                super().__init__(timeout=30)

            @discord.ui.button(label="✅ Confirm", style=discord.ButtonStyle.green)
            async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
                if interaction.user.id != ctx.author.id:
                    await interaction.response.send_message("Not your rebirth!", ephemeral=True)
                    return
                rebirths = p.get('rebirths', 0) + 1
                rebirth_bonus = rebirths * 10
                mult = 1 + rebirth_bonus / 100
                race_base = RACES.get(p['race'], RACES['Human'])
                new_hp  = int(race_base['hp']  * mult)
                new_str = int(race_base['str'] * mult)
                new_mag = int(race_base['mag'] * mult)
                new_def = int(race_base['def'] * mult)
                for slot_item in p.get('equipped', {}).values():
                    if slot_item:
                        for stat, val in slot_item.get('stats', {}).items():
                            if stat == 'hp':  new_hp  += val
                            if stat == 'str': new_str += val
                            if stat == 'mag': new_mag += val
                            if stat == 'def': new_def += val
                players.update({
                    'level': 1, 'exp': 0,
                    'rebirths': rebirths,
                    'rebirth_bonus': rebirth_bonus,
                    'current_arc': 1,
                    'current_enemy': 1,
                    'unspent_points': 0,
                    'hp': new_hp, 'str': new_str, 'mag': new_mag, 'def': new_def
                }, Player.id == user_id)
                embed = discord.Embed(title="🔁 Rebirth Complete!", color=GOLD)
                embed.add_field(name="Rebirths", value=f"`{rebirths}`", inline=True)
                embed.add_field(name="Permanent Bonus", value=f"`+{rebirth_bonus}%` all stats!", inline=True)
                embed.add_field(name="New Stats", value=f"❤️ `{new_hp}` • ⚔️ `{new_str}` • ✨ `{new_mag}` • 🛡️ `{new_def}`", inline=False)
                embed.add_field(name="Kept", value="✅ Inventory • ✅ Nexcoins • ✅ Starshards", inline=False)
                embed.add_field(name="Reset", value="❌ Level • ❌ EXP • ❌ Arc Progress", inline=False)
                await interaction.response.edit_message(embed=embed, view=None)

            @discord.ui.button(label="❌ Cancel", style=discord.ButtonStyle.red)
            async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
                await interaction.response.edit_message(
                    embed=discord.Embed(description="Rebirth cancelled.", color=GOLD), view=None)

        rebirths = p.get('rebirths', 0)
        next_bonus = (rebirths + 1) * 10
        embed = discord.Embed(title="🔁 Confirm Rebirth?", color=GOLD)
        embed.add_field(name="Next Rebirth Bonus", value=f"`+{next_bonus}%` permanent stat boost!", inline=False)
        embed.add_field(name="Keep", value="✅ Inventory\n✅ Nexcoins\n✅ Starshards", inline=True)
        embed.add_field(name="Lose", value="❌ Level\n❌ EXP\n❌ Arc Progress", inline=True)
        await ctx.send(embed=embed, view=RebirthView())

    @commands.command(name="sell")
    async def sell(self, ctx, uid: str = None):
        if not uid:
            await ctx.send(embed=discord.Embed(description="Usage: `!sell <item_id>`\nSells materials and drops from your inventory.", color=GOLD))
            return
        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return
        p = p[0]
        inv = p.get('inventory', [])
        item = next((i for i in inv if i.get('uid', '').lower() == uid.lower()), None)
        if not item:
            await ctx.send(embed=discord.Embed(description=f"❌ Item `{uid}` not found in your inventory!", color=GOLD))
            return
        _UNSELLABLE = ('weapon', 'armor', 'head_armor', 'body_armor', 'pet', 'buff', 'consumable', 'itempack', 'petpack')
        if item.get('type') in _UNSELLABLE:
            await ctx.send(embed=discord.Embed(
                description=f"❌ **{item['name']}** can't be sold!\nOnly materials, drops, and raid drops can be sold with `!sell`.",
                color=GOLD))
            return
        price_ranges = {'Godly': (4500, 9000),
            'Common':     (100,   300),
            'Uncommon':   (300,   500),
            'Rare':       (500,   900),
            'Epic':       (900,   1500),
            'Legendary':  (1500,  3000),
            'Mythic':     (3000,  6000),
            'Divine':     (6000,  12000),
            'Celestial':  (10000, 25000),
        }
        rarity = item.get('rarity', 'Common')
        low, high = price_ranges.get(rarity, (100, 300))
        price = random.randint(low, high)
        inv.remove(item)
        new_coins = p.get('nexcoins', 0) + price
        players.update({'inventory': inv, 'nexcoins': new_coins}, Player.id == user_id)
        embed = discord.Embed(title=f"{NC_ICON} Item Sold!", color=GOLD)
        embed.add_field(name="Item", value=f"**{item['name']}** `{rarity}`", inline=True)
        embed.add_field(name=f"{NC_ICON} Earned", value=f"`{price:,}`", inline=True)
        embed.add_field(name=f"{NC_ICON} New Balance", value=f"`{new_coins:,}`", inline=False)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="sellall", aliases=["sa"])
    async def sellall(self, ctx, rarity_filter: str = None):
        user_id = str(ctx.author.id)
        found = players.search(Player.id == user_id)
        if not found:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return
        p = found[0]
        inv = p.get('inventory', [])
        unsellable = ('weapon', 'armor', 'head_armor', 'body_armor', 'pet', 'buff', 'consumable', 'itempack', 'petpack')
        price_ranges = {'Godly': (4500, 9000),
            'Common': (100, 300), 'Uncommon': (300, 500), 'Rare': (500, 900),
            'Epic': (900, 1500), 'Legendary': (1500, 3000), 'Mythic': (3000, 6000),
            'Divine': (6000, 12000), 'Celestial': (10000, 25000),
        }
        wanted = rarity_filter.capitalize() if rarity_filter else None
        keep = []
        counts = {}
        total = 0
        for it in inv:
            if it.get('type') in unsellable or (wanted and it.get('rarity') != wanted):
                keep.append(it)
                continue
            rarity = it.get('rarity', 'Common')
            low, high = price_ranges.get(rarity, (100, 300))
            total += random.randint(low, high)
            counts[rarity] = counts.get(rarity, 0) + 1
        if not counts:
            await ctx.send(embed=discord.Embed(description="❌ You have no materials or drops to sell!", color=GOLD))
            return
        new_coins = p.get('nexcoins', 0) + total
        players.update({'inventory': keep, 'nexcoins': new_coins}, Player.id == user_id)
        summary = "\n".join(f"{n}x {r}" for r, n in counts.items())
        embed = discord.Embed(title=f"{NC_ICON} Sold Everything!", color=GOLD)
        embed.add_field(name="Items Sold", value=f"`{sum(counts.values())}` total\n{summary}", inline=False)
        embed.add_field(name=f"{NC_ICON} Earned", value=f"`{total:,}`", inline=True)
        embed.add_field(name=f"{NC_ICON} New Balance", value=f"`{new_coins:,}`", inline=True)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="cooldown", aliases=["cd"])
    async def cooldown(self, ctx):
        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet!", color=GOLD))
            return

        p = p[0]
        now = time.time()

        def fmt(last, secs):
            rem = secs - (now - last)
            if rem <= 0:
                return "✅ Ready!"
            h = int(rem // 3600)
            m = int((rem % 3600) // 60)
            s = int(rem % 60)
            if h > 0:
                return f"⏰ {h}h {m}m"
            elif m > 0:
                return f"⏰ {m}m {s}s"
            return f"⏰ {s}s"

        embed = discord.Embed(title=f"⏱️ {ctx.author.name}'s Cooldowns", color=GOLD)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.add_field(name="📅 Daily", value=fmt(p.get('last_daily', 0), 86400), inline=True)
        embed.add_field(name="⏰ Hourly", value=fmt(p.get('last_hourly', 0), 3600), inline=True)
        embed.add_field(name="🗺️ Explore", value=fmt(p.get('last_explore', 0), 3600), inline=True)
        embed.add_field(name="🗳️ Vote", value=fmt(p.get('last_vote', 0), 43200), inline=True)
        embed.add_field(name="🚀 Travel", value=fmt(p.get('last_travel', 0), 3600), inline=True)
        embed.add_field(name="🌿 Gather", value=fmt(p.get('last_gather', 0), 300), inline=True)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.add_field(name="📦 Item Pack", value=fmt(p.get('last_item_pack', 0), 3600), inline=True)
        embed.add_field(name="🐾 Pet Pack", value=fmt(p.get('last_pet_pack', 0), 3600), inline=True)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        await ctx.send(embed=embed)

    @commands.command(name="setprefix")
    async def setprefix(self, ctx, new_prefix: str = None):
        if not new_prefix:
            await ctx.send(embed=discord.Embed(
                description="Usage: `!setprefix <symbol>`\nAllowed: `! $ - * ? .`", color=GOLD))
            return
        if new_prefix not in ALLOWED_PREFIXES:
            await ctx.send(embed=discord.Embed(
                title="⚠️ Invalid Prefix",
                description=f"`{new_prefix}` not allowed!\nAllowed: `! $ - * ? .`", color=GOLD))
            return

        Prefix = Query()
        user_id = str(ctx.author.id)

        if prefixes_table.search(Prefix.id == user_id):
            prefixes_table.update({'prefix': new_prefix}, Prefix.id == user_id)
        else:
            prefixes_table.insert({'id': user_id, 'prefix': new_prefix})

        await ctx.send(embed=discord.Embed(
            title="✅ Prefix Updated!",
            description=f"Your prefix is now `{new_prefix}`\nExample: `{new_prefix}profile`",
            color=GOLD))

async def setup(bot):
    await bot.add_cog(Economy(bot))