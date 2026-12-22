import discord
from discord.ext import commands
from tinydb import Query
from db import players, raids_table, Player, generate_item_uid
import random
import asyncio
import time

Raid = Query()

GOLD = 0xFFD700

BOSSES = [
    {"id": 1,  "name": "The Broodmother",          "tier": 1, "hp": 500000,   "atk": 10000,  "def": 3500,   "passive": "Infestation",     "passive_desc": "Spawns a spider minion that deals extra damage"},
    {"id": 2,  "name": "Goblin King Grik",          "tier": 1, "hp": 525000,   "atk": 10100,  "def": 3500,   "passive": "Coward's Command", "passive_desc": "Gains +30% DEF when HP falls below 50%"},
    {"id": 3,  "name": "Corrupted Oak Ent",         "tier": 1, "hp": 550000,   "atk": 10200,  "def": 3500,  "passive": "Deep Roots",       "passive_desc": "Regenerates 15% Max HP upon reaching 50%"},
    {"id": 4,  "name": "The Shadow Stalker",        "tier": 1, "hp": 600000,   "atk": 10300,  "def": 3500,   "passive": "Flicker",          "passive_desc": "Gains 30% evasion when HP falls below 50%"},
    {"id": 5,  "name": "Arch-Necromancer Malakor",  "tier": 2, "hp": 700000,  "atk": 10400,  "def": 3900,  "passive": "Soul Feast",       "passive_desc": "Heals for 30% of damage dealt for the rest of the fight"},
    {"id": 6,  "name": "The Bloodless Executioner", "tier": 2, "hp": 750000,  "atk": 10500,  "def": 3900,  "passive": "Heavy Cleave",     "passive_desc": "Deals an extra 50% damage hit on activation"},
    {"id": 7,  "name": "Skeletal Titan",            "tier": 2, "hp": 800000,  "atk": 10600,  "def": 3900,  "passive": "Bone Armor",       "passive_desc": "Reduces your damage by 25% for the rest of the fight"},
    {"id": 8,  "name": "The Banshee Queen",         "tier": 2, "hp": 900000,   "atk": 10700,  "def": 3900,  "passive": "Screech",          "passive_desc": "Reduces your damage by 20% for the rest of the fight"},
    {"id": 9,  "name": "Infernal Wyrm",             "tier": 3, "hp": 1000000,  "atk": 10800,  "def": 4300,  "passive": "Blazing Aura",     "passive_desc": "Ignites, dealing bonus fire damage each turn"},
    {"id": 10, "name": "Dreadlord of the Pit",      "tier": 3, "hp": 1050000,  "atk": 10900, "def": 4300,  "passive": "Terror",           "passive_desc": "Reduces your damage by 15% for the rest of the fight"},
    {"id": 11, "name": "Empress of the Oasis",      "tier": 3, "hp": 1150000,  "atk": 11000, "def": 4300,  "passive": "Mirage",           "passive_desc": "50% of your attacks hit a mirage and deal no damage"},
    {"id": 12, "name": "Colossus of Iron & Rust",   "tier": 3, "hp": 1300000,  "atk": 11100,  "def": 4300,  "passive": "Unstoppable",      "passive_desc": "Immune to CC; deals an extra hit on activation"},
    {"id": 13, "name": "Frost-Giant Overlord",      "tier": 4, "hp": 1500000,  "atk": 11200, "def": 4700,  "passive": "Permafrost",       "passive_desc": "Reduces your damage by 25% for the rest of the fight"},
    {"id": 14, "name": "The Ancient Phoenix",       "tier": 4, "hp": 1600000,  "atk": 11300, "def": 4700,  "passive": "Rebirth",          "passive_desc": "Revives once with 30% HP upon first death"},
    {"id": 15, "name": "Serpent of the Depths",     "tier": 4, "hp": 1750000,  "atk": 11400, "def": 4700,  "passive": "Tidal Shield",     "passive_desc": "Gains a shield worth 10% of max HP"},
    {"id": 16, "name": "The Silent Assassin Prime", "tier": 4, "hp": 1900000,  "atk": 11500, "def": 4700,  "passive": "Expose Flaw",      "passive_desc": "Boss ATK increases by 50% for the rest of the fight"},
    {"id": 17, "name": "Void Emperor Zerath",       "tier": 5, "hp": 2200000, "atk": 11600, "def": 5000, "passive": "Nullification",    "passive_desc": "Clears your active buffs and deals a power strike"},
    {"id": 18, "name": "Time-Eater Chronos",        "tier": 5, "hp": 2500000, "atk": 11800, "def": 5000, "passive": "Time Loop",        "passive_desc": "Attacks twice for the rest of the fight"},
    {"id": 19, "name": "Nebula Dragon Bahamut",     "tier": 5, "hp": 2750000, "atk": 11900, "def": 5000, "passive": "Cosmic Collapse",  "passive_desc": "Deals catastrophic bonus damage on activation"},
    {"id": 20, "name": "The Genesis Architect",     "tier": 5, "hp": 3000000, "atk": 12000, "def": 5000, "passive": "Divine Order",     "passive_desc": "Immune to reduction effects; unleashes divine wrath"},
]

TIER_NAMES = {
    1: "Early Game",
    2: "Mid Game",
    3: "Elemental",
    4: "Late Game",
    5: "Godly"
}

active_raids = {}

def calculate_damage(atk, def_stat):
    base = max(atk // 5, atk - def_stat // 2)
    return max(1, int(base * random.uniform(0.85, 1.15)))

class RaidJoinView(discord.ui.View):
    def __init__(self, raid_data, spawner_id, channel):
        super().__init__(timeout=300)
        self.raid_data = raid_data
        self.spawner_id = spawner_id
        self.channel = channel
        self.players = []
        self.started = False
        self.message = None

    async def get_embed(self):
        boss = self.raid_data
        embed = discord.Embed(
            title=f"👹 Raid — {boss['name']}",
            description=f"**Passive:** {boss['passive']} — *{boss['passive_desc']}*",
            color=0xFF4444)
        embed.add_field(name="<:hp:1530891103379652749> HP", value=f"`{boss['hp']:,}`", inline=True)
        embed.add_field(name="⚔️ ATK", value=f"`{boss['atk']:,}`", inline=True)
        embed.add_field(name="<:def:1530891180173295738> DEF", value=f"`{boss['def']:,}`", inline=True)
        embed.add_field(name="🏆 Tier", value=f"`{TIER_NAMES[boss['tier']]}`", inline=True)
        embed.add_field(name="👥 Players", value=f"`{len(self.players)}/5`", inline=True)
        embed.add_field(name="⏰ Time", value="`5 minutes to join`", inline=True)

        if self.players:
            player_list = "\n".join([f"• {p['name']}" for p in self.players])
            embed.add_field(name="Players Joined", value=player_list, inline=False)

        embed.set_footer(text="Nexworld RPG • Click Enter Raid to join!")
        return embed

    @discord.ui.button(label="⚔️ Enter Raid", style=discord.ButtonStyle.green)
    async def enter_raid(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_id = str(interaction.user.id)

        if any(p['id'] == user_id for p in self.players):
            await interaction.response.send_message("You already joined this raid!", ephemeral=True)
            return

        if len(self.players) >= 5:
            await interaction.response.send_message("This raid is full! (Max 5 players)", ephemeral=True)
            return

        p = players.search(Player.id == user_id)
        if not p:
            await interaction.response.send_message("You haven't started yet! Use `!start` to begin.", ephemeral=True)
            return

        p = p[0]
        if p.get('banned', False):
            await interaction.response.send_message("You are banned from Nexworld!", ephemeral=True)
            return

        self.players.append({
            'id': user_id,
            'name': interaction.user.name,
            'hp': p['hp'],
            'str': p['str'],
            'mag': p['mag'],
            'def': p['def'],
            'level': p.get('level', 1),
            'race': p['race']
        })

        await interaction.response.edit_message(embed=await self.get_embed(), view=self)

    @discord.ui.button(label="⚡ Force Start", style=discord.ButtonStyle.red)
    async def force_start(self, interaction: discord.Interaction, button: discord.ui.Button):
        if str(interaction.user.id) != self.spawner_id:
            await interaction.response.send_message("Only the raid spawner can force start!", ephemeral=True)
            return

        if len(self.players) == 0:
            await interaction.response.send_message("At least 1 player must join first!", ephemeral=True)
            return

        self.started = True
        for child in self.children:
            child.disabled = True

        await interaction.response.edit_message(view=self)
        await self.start_raid()

    async def start_raid(self):
        boss = self.raid_data
        boss_hp = boss['hp']
        total_boss_hp = boss['hp']

        for i, player in enumerate(self.players):
            if boss_hp <= 0:
                break

            embed = discord.Embed(
                title=f"⚔️ {player['name']}'s Turn vs {boss['name']}",
                color=GOLD)
            embed.add_field(
                name=f"👹 {boss['name']}",
                value=f"<:hp:1530891103379652749> HP: `{boss_hp:,}` / `{total_boss_hp:,}`",
                inline=False)
            embed.add_field(
                name=f"👤 {player['name']}",
                value=f"<:hp:1530891103379652749> HP: `{player['hp']:,}`",
                inline=False)
            embed.add_field(
                name="Remaining Players",
                value=f"`{len(self.players) - i}` player(s) after this turn",
                inline=False)
            embed.set_footer(text="You have 2 minutes to act!")

            from stats import build_battle_player
            view = RaidBattleView(build_battle_player(player), boss, boss_hp, total_boss_hp, i, self.players)
            msg = await self.channel.send(embed=embed, view=view)
            view.message = msg

            await view.wait()

            if view.boss_hp <= 0:
                await self.end_raid(won=True, remaining_players=self.players[i+1:], fighters=self.players[:i+1], damage_dealt=view.total_damage)
                return

            boss_hp = view.boss_hp

            if view.timed_out:
                await self.channel.send(f"⏰ {player['name']} ran out of time! Moving to next player...")

        await self.end_raid(won=False, remaining_players=[], fighters=self.players, damage_dealt=0)

    async def end_raid(self, won, remaining_players, fighters, damage_dealt):
        boss = self.raid_data

        if won:
            embed = discord.Embed(
                title=f"🎉 Raid Victory! {boss['name']} defeated!",
                color=0x00FF00)

            rewards_text = ""
            for player in fighters:
                coin_reward = random.randint(75000, 120000)
                from stats import weekend_exp_multiplier
                exp_reward = int(random.randint(10000, 15000) * weekend_exp_multiplier())
                p = players.search(Player.id == player['id'])
                if p:
                    p = p[0]
                    new_coins = p.get('nexcoins', 0) + coin_reward
                    new_exp = p.get('exp', 0) + exp_reward
                    nexite_reward = random.randint(25, 110)
                    players.update({'nexcoins': new_coins, 'exp': new_exp, 'nexite': p.get('nexite', 0) + nexite_reward}, Player.id == player['id'])

                item_drop = None
                if random.random() < 0.5:
                    drop_rarities = ["Epic", "Epic", "Legendary"]
                    item_drop = random.choice(["Void Shard", "Chaos Crystal", "Storm Feather", "Dragon Scale Fragment", "Soul Ember", "Abyss Rune"])
                    rarity = random.choice(drop_rarities)
                    p_data = players.search(Player.id == player['id'])
                    if p_data:
                        inv = p_data[0].get('inventory', [])
                        uid = generate_item_uid()
                        inv.append({'uid': uid, 'name': item_drop, 'rarity': rarity, 'type': 'raid_drop'})
                        players.update({'inventory': inv}, Player.id == player['id'])

                rewards_text += f"**{player['name']}** — `{coin_reward:,}` Nexcoins, `{exp_reward:,}` EXP, <:nexite:1567658459342831636> `{nexite_reward}` Nexite"
                if item_drop:
                    rewards_text += f", 🎁 {item_drop} `{rarity}`"
                rewards_text += "\n"

            for player in remaining_players:
                consolation = random.randint(35000, 60000)
                from stats import weekend_exp_multiplier
                exp_reward = int(random.randint(5000, 7500) * weekend_exp_multiplier())
                p = players.search(Player.id == player['id'])
                if p:
                    p = p[0]
                    new_coins = p.get('nexcoins', 0) + consolation
                    new_exp = p.get('exp', 0) + exp_reward
                    nexite_support = random.randint(10, 40)
                    players.update({'nexcoins': new_coins, 'exp': new_exp, 'nexite': p.get('nexite', 0) + nexite_support}, Player.id == player['id'])
                rewards_text += f"**{player['name']}** — `{consolation:,}` Nexcoins (supported), `{exp_reward:,}` EXP, <:nexite:1567658459342831636> `{nexite_support}` Nexite\n"

            embed.add_field(name="🏆 Rewards", value=rewards_text or "No rewards", inline=False)
            embed.set_footer(text="Nexworld RPG • Your fate has been decided")
            await self.channel.send(embed=embed)

        else:
            embed = discord.Embed(
                title=f"💀 Raid Failed! {boss['name']} was too powerful!",
                description="All players were defeated. No rewards earned.",
                color=0xFF0000)
            embed.set_footer(text="Nexworld RPG • Train harder and try again!")
            await self.channel.send(embed=embed)

class RaidBattleView(discord.ui.View):
    def __init__(self, player, boss, boss_hp, total_boss_hp, player_index, all_players):
        super().__init__(timeout=120)
        self.player = player
        self.boss = boss
        self.boss_hp = boss_hp
        self.total_boss_hp = total_boss_hp
        self.player_index = player_index
        self.all_players = all_players
        self.player_hp = player['hp']
        self.skill_uses = 0
        self.special_available = True
        self.total_damage = 0
        self.timed_out = False
        self.message = None
        self.turn = 1
        self.ability_used = False
        self.player_dmg_mult = 1.0
        self.boss_atk_mult = 1.0
        self.boss_evasion = 0.0
        self.player_evasion = 0.0
        self.boss_heals_on_hit = False
        self.boss_extra_fire = 0
        self.boss_attacks_twice = False
        self.boss_rebirth_ready = False
        self.boss_rebirth_used = False
        self.boss_shield = 0
        self.player_shield_hp = 0
        self.buff_all_pct = 0
        self.buff_all_until = 0
        self.buff_str_pct = 0
        self.buff_str_until = 0
        self.buff_def_pct = 0
        self.buff_def_until = 0
        self.reflect_pct = 0
        self.evade_chance = 0
        self.boss_atk_debuff_pct_skill = 0
        self.boss_atk_debuff_until = 0
        self.boss_def_debuff_pct = 0
        self.boss_stunned = False
        self.boss_dot_pct = 0
        self.boss_dot_ticks_remaining = 0

        from main import RACE_SKILLS, get_skill_name
        race = player['race']
        level = player.get('level', 1)
        special = RACE_SKILLS[race]['special']

        s1 = get_skill_name(race, 0, level)
        s2 = get_skill_name(race, 1, level)
        s3 = get_skill_name(race, 2, level)
        s4 = get_skill_name(race, 3, level)
        sp = special['name'] if level >= special['unlock_level'] else "🔒 Special"

        self.children[0].label = s1
        self.children[1].label = s2
        self.children[2].label = s3
        self.children[3].label = s4
        self.children[4].label = sp
        self.children[4].disabled = not (self.special_available and level >= special['unlock_level'])

    def get_hp_bar(self, current, maximum, length=10):
        filled = int((current / maximum) * length)
        filled = max(0, min(length, filled))
        bar = "█" * filled + "░" * (length - filled)
        return f"`[{bar}]` {current:,}/{maximum:,}"

    async def get_embed(self, result_text=""):
        embed = discord.Embed(
            title=f"⚔️ {self.player['name']} vs {self.boss['name']}",
            color=GOLD)
        embed.add_field(
            name=f"👹 {self.boss['name']}",
            value=f"<:hp:1530891103379652749> {self.get_hp_bar(self.boss_hp, self.total_boss_hp)}",
            inline=False)
        embed.add_field(
            name=f"👤 {self.player['name']}",
            value=f"<:hp:1530891103379652749> {self.get_hp_bar(self.player_hp, self.player['hp'])}",
            inline=False)
        embed.add_field(name="🔄 Turn", value=f"`{self.turn}`", inline=True)
        embed.add_field(name="⚡ Skill Uses", value=f"`{self.skill_uses}`", inline=True)
        if result_text:
            embed.add_field(name="📋 Result", value=result_text, inline=False)
        embed.set_footer(text="2 minutes to act! Nexworld RPG")
        return embed

    async def on_timeout(self):
        self.timed_out = True
        for child in self.children:
            child.disabled = True
        if self.message:
            await self.message.edit(view=self)
        self.stop()

    def _check_user(self, interaction):
        return str(interaction.user.id) == self.player['id']

    def _apply_ability(self):
        passive = self.boss.get('passive', '').lower()
        name = self.boss.get('passive', '?')
        text = f"\n\n⚠️ **{self.boss['name']}** activates **{name}!**"
        if 'infestation' in passive:
            extra = int(self.boss['atk'] * 0.4)
            self.player_hp -= extra
            text += f"\n🕷️ Spider minion strikes for **{extra:,}** damage!"
        elif "coward" in passive:
            self.boss_atk_mult = max(self.boss_atk_mult, 1.3)
            text += "\n🛡️ Goblin King cowers — boss gains +30% ATK!"
        elif "deep roots" in passive:
            heal = int(self.total_boss_hp * 0.15)
            self.boss_hp = min(self.total_boss_hp, self.boss_hp + heal)
            text += f"\n🌱 Boss regenerates **{heal:,}** HP!"
        elif "flicker" in passive:
            self.player_evasion = 0.3
            text += "\n💨 Boss gains 30% evasion — your attacks may miss!"
        elif "soul feast" in passive:
            self.boss_heals_on_hit = True
            text += "\n🩸 Boss now heals 30% of damage dealt each turn!"
        elif "heavy cleave" in passive:
            extra = int(self.boss['atk'] * 0.5)
            self.player_hp -= extra
            text += f"\n⚔️ Heavy Cleave deals an extra **{extra:,}** damage!"
        elif "bone armor" in passive:
            self.player_dmg_mult *= 0.75
            text += "\n🦴 Bone Armor activated — your damage reduced by 25%!"
        elif "screech" in passive:
            self.player_dmg_mult *= 0.80
            text += "\n😱 Screech — your damage reduced by 20%!"
        elif "blazing aura" in passive:
            self.boss_extra_fire = max(1, int(self.boss['atk'] * 0.15))
            text += f"\n🔥 Blazing Aura! Boss deals **{self.boss_extra_fire:,}** bonus fire damage each turn!"
        elif "terror" in passive:
            self.player_dmg_mult *= 0.85
            text += "\n😨 Terror — your damage reduced by 15%!"
        elif "mirage" in passive:
            self.player_evasion = 0.5
            text += "\n🌫️ Mirage! 50% of your attacks now hit a fake target!"
        elif "unstoppable" in passive:
            extra = int(self.boss['atk'] * 0.6)
            self.player_hp -= extra
            text += f"\n💥 Unstoppable surge — takes an extra swing for **{extra:,}** damage!"
        elif "permafrost" in passive:
            self.player_dmg_mult *= 0.75
            text += "\n❄️ Permafrost — your damage reduced by 25%!"
        elif "rebirth" in passive:
            self.boss_rebirth_ready = True
            text += "\n🔥 The Phoenix prepares to rise from the ashes!"
        elif "tidal shield" in passive:
            self.boss_shield = int(self.total_boss_hp * 0.10)
            text += f"\n🌊 Boss gains a **{self.boss_shield:,}** HP Tidal Shield!"
        elif "expose flaw" in passive:
            self.boss_atk_mult *= 1.5
            text += "\n🗡️ Expose Flaw — boss ATK increased by 50%!"
        elif "nullification" in passive:
            extra = int(self.boss['atk'] * 0.8)
            self.player_hp -= extra
            text += f"\n✨ Nullification strike deals **{extra:,}** damage!"
        elif "time loop" in passive:
            self.boss_attacks_twice = True
            text += "\n⏱️ Time Loop — boss now attacks twice each turn!"
        elif "cosmic collapse" in passive:
            extra = int(self.boss['atk'] * 2.0)
            self.player_hp -= extra
            text += f"\n💥 **Cosmic Collapse!** Catastrophic AoE deals **{extra:,}** damage!"
        elif "divine order" in passive:
            extra = int(self.boss['atk'] * 1.0)
            self.player_hp -= extra
            text += f"\n✨ Divine wrath descends — **{extra:,}** holy damage!"
        return text

    async def use_skill(self, interaction, skill_index):
        from main import RACE_SKILLS, get_skill_name, get_skill_effect
        race = self.player['race']
        level = self.player.get('level', 1)
        skill_name = get_skill_name(race, skill_index, level)
        effect = get_skill_effect(race, skill_index, level)
        from stats import scale_effect
        effect = scale_effect(effect, self.player.get('magic_power', 0))

        best_atk = max(self.player['str'], self.player['mag'])
        heal_amt = 0
        skip_damage = False
        extra_note = ""

        if effect and effect.get('type') == 'heal_and_damage':
            mult = effect.get('dmg_mult', 1.0)
            heal_amt = int(self.player['hp'] * effect.get('heal_pct', 0))
            self.player_hp = min(self.player['hp'], self.player_hp + heal_amt)
        elif effect and effect.get('type') == 'pierce_damage':
            mult = effect.get('dmg_mult', 1.8)
        elif effect and effect.get('type') == 'hybrid_damage':
            mult = effect.get('dmg_mult', 1.5)
            best_atk = int(self.player['str'] * 1.25)
        elif effect and effect.get('type') == 'damage':
            mult = effect.get('dmg_mult', 1.4)
        elif effect and effect.get('type') == 'heal':
            heal_amt = int(self.player['hp'] * effect.get('heal_pct', 0.2))
            self.player_hp = min(self.player['hp'], self.player_hp + heal_amt)
            mult = 0
            skip_damage = True
        elif effect and effect.get('type') == 'damage_self_cost':
            mult = effect.get('dmg_mult', 1.8)
        elif effect and effect.get('type') == 'first_strike_damage':
            mult = effect.get('dmg_mult', 1.6) + (effect.get('bonus_mult', 0.5) if self.turn == 1 else 0)
        elif effect and effect.get('type') == 'damage_and_debuff':
            mult = effect.get('dmg_mult', 1.2)
            pct = effect.get('pct', 0.15)
            duration = effect.get('duration', 2)
            self.boss_atk_debuff_pct_skill = pct
            self.boss_atk_debuff_until = time.time() + (duration * 40)
            extra_note = f"\n💢 Weakened the boss's ATK by {int(pct*100)}%!"
        elif effect and effect.get('type') == 'damage_and_stun':
            mult = effect.get('dmg_mult', 1.3)
        elif effect and effect.get('type') == 'execute_low_hp':
            missing_pct = 1 - (self.player_hp / self.player['hp'])
            mult = effect.get('dmg_mult', 1.5) + (missing_pct * effect.get('bonus_per_missing_pct', 1.5))
        elif effect and effect.get('type') == 'buff_self':
            pct = effect.get('pct', 0.2)
            duration = effect.get('duration', 2)
            until = time.time() + (duration * 40)
            if effect.get('stat') == 'all':
                self.buff_all_until = until
                self.buff_all_pct = pct
            elif effect.get('stat') == 'str':
                self.buff_str_until = until
                self.buff_str_pct = pct
            elif effect.get('stat') == 'def':
                self.buff_def_until = until
                self.buff_def_pct = pct
            mult = 0
            skip_damage = True
            extra_note = f"\n💪 Boosted your {effect.get('stat')} by {int(pct*100)}%!"
        elif effect and effect.get('type') == 'reflect':
            self.reflect_pct = effect.get('reflect_pct', 0.25)
            mult = 0
            skip_damage = True
            extra_note = f"\n🔄 Readies a counter for {int(self.reflect_pct*100)}% reflect damage!"
        elif effect and effect.get('type') == 'evade':
            self.evade_chance = effect.get('chance', 0.3)
            mult = 0
            skip_damage = True
            extra_note = f"\n💨 {int(self.evade_chance*100)}% chance to dodge the boss's next attack!"
        elif effect and effect.get('type') == 'dot':
            pct = effect.get('pct', 0.05)
            self.boss_dot_pct = pct
            self.boss_dot_ticks_remaining = effect.get('ticks', 3)
            mult = 1.0
        elif effect and effect.get('type') == 'debuff_enemy':
            pct = effect.get('pct', 0.15)
            stat = effect.get('stat', 'def')
            if stat == 'def':
                self.boss_def_debuff_pct = pct
            else:
                self.boss_atk_debuff_pct_skill = pct
                self.boss_atk_debuff_until = time.time() + (effect.get('duration', 3) * 40)
            mult = 0
            skip_damage = True
            extra_note = f"\n💢 Weakened the boss's {stat.upper()} by {int(pct*100)}%!"
        elif effect and effect.get('type') == 'shield':
            amt = int(self.player['hp'] * effect.get('shield_pct', 0.2))
            self.player_shield_hp += amt
            mult = 0
            skip_damage = True
            extra_note = f"\n\U0001F6E1\uFE0F Granted a {amt:,} HP shield!"
        else:
            mult = 1.4

        if effect and effect.get('type') == 'damage_self_cost':
            cost = int(self.player['hp'] * effect.get('hp_cost_pct', 0.05))
            self.player_hp = max(1, self.player_hp - cost)

        now_atk = time.time()
        atk_mult = 1.0
        if now_atk < self.buff_all_until:
            atk_mult += self.buff_all_pct
        if now_atk < self.buff_str_until:
            atk_mult += self.buff_str_pct
        best_atk = int(best_atk * atk_mult)

        self.skill_uses += 1

        if skip_damage:
            result = f"\u2728 **{skill_name}** activated!{extra_note}"
            if heal_amt:
                result += f" Healed **{heal_amt:,}** HP!"
        else:
            raw_dmg = int(best_atk * mult * self.player_dmg_mult)
            if random.random() < self.player_evasion:
                result = f"\U0001F4A8 Your **{skill_name}** hit a mirage \u2014 0 damage!"
            elif self.boss_shield > 0:
                tentative = calculate_damage(raw_dmg, self.boss['def'])
                absorbed = min(self.boss_shield, tentative)
                dmg = max(0, tentative - absorbed)
                self.boss_shield = max(0, self.boss_shield - absorbed)
                self.boss_hp -= dmg
                self.total_damage += dmg
                result = f"\U0001F30A Shield absorbed **{absorbed:,}**! **{skill_name}** dealt **{dmg:,}** damage!"
            else:
                dmg = calculate_damage(raw_dmg, self.boss['def'])
                result = f"\u2728 **{skill_name}** dealt **{dmg:,}** damage!" + (f" Healed **{heal_amt:,}** HP!" if heal_amt else "")
                self.boss_hp -= dmg
                self.total_damage += dmg
                if self.boss_extra_fire > 0:
                    self.boss_hp -= self.boss_extra_fire
                    result += f"\n\U0001F525 Blazing Aura deals **{self.boss_extra_fire:,}** fire damage!"
            if extra_note:
                result += extra_note

        if not self.special_available and self.skill_uses >= 2:
            self.special_available = True
            special = RACE_SKILLS[race]['special']
            if level >= special['unlock_level']:
                self.children[4].disabled = False

        if not self.ability_used and self.boss_hp > 0 and self.boss_hp <= self.total_boss_hp * 0.5:
            self.ability_used = True
            result += self._apply_ability()

        if self.boss_hp <= 0:
            if self.boss_rebirth_ready and not self.boss_rebirth_used:
                self.boss_rebirth_used = True
                self.boss_rebirth_ready = False
                self.boss_hp = int(self.total_boss_hp * 0.3)
                result += f"\n🔥 **The Phoenix rises with {self.boss_hp:,} HP!**"
            else:
                for child in self.children:
                    child.disabled = True
                await interaction.response.edit_message(embed=await self.get_embed(result + "\n✅ **Boss defeated!**"), view=self)
                self.stop()
                return

        now_counter = time.time()
        boss_atk = int(self.boss['atk'] * self.boss_atk_mult)
        if now_counter < self.boss_atk_debuff_until:
            boss_atk = int(boss_atk * (1 - self.boss_atk_debuff_pct_skill))

        effective_def = self.player['def']
        if now_counter < self.buff_all_until:
            effective_def = int(effective_def * (1 + self.buff_all_pct))
        if now_counter < self.buff_def_until:
            effective_def = int(effective_def * (1 + self.buff_def_pct))

        if self.boss_stunned:
            result += f"\n\U0001F4AB {self.boss['name']} is stunned and cannot attack!"
            self.boss_stunned = False
            boss_dmg = 0
        elif self.evade_chance > 0 and random.random() < self.evade_chance:
            result += f"\n\U0001F4A8 You dodged {self.boss['name']}'s attack!"
            self.evade_chance = 0
            boss_dmg = 0
        else:
            self.evade_chance = 0
            boss_dmg = calculate_damage(boss_atk, effective_def)
            if self.boss_attacks_twice:
                boss_dmg += calculate_damage(boss_atk, effective_def)
            if self.boss_heals_on_hit and boss_dmg > 0:
                heal = int(boss_dmg * 0.3)
                self.boss_hp = min(self.total_boss_hp, self.boss_hp + heal)
                result += f"\n\U0001FA79 Boss healed **{heal:,}** HP!"
            if self.player_shield_hp > 0:
                absorbed = min(self.player_shield_hp, boss_dmg)
                self.player_shield_hp -= absorbed
                boss_dmg -= absorbed
                if absorbed > 0:
                    result += f"\n\U0001F6E1\uFE0F Shield absorbed **{absorbed:,}** damage!"
            if self.reflect_pct > 0 and boss_dmg > 0:
                reflected = int(boss_dmg * self.reflect_pct)
                self.boss_hp -= reflected
                result += f"\n\U0001F504 Reflected **{reflected:,}** damage back!"
                self.reflect_pct = 0
            self.player_hp -= boss_dmg
            if boss_dmg > 0:
                result += f"\n{self.boss['name']} dealt **{boss_dmg:,}** back!"

        if self.boss_dot_ticks_remaining > 0:
            self.boss_dot_ticks_remaining -= 1
            if self.boss_dot_ticks_remaining > 0:
                dot_dmg = int(self.total_boss_hp * self.boss_dot_pct)
                self.boss_hp -= dot_dmg
                result += f"\n\u2620\uFE0F Poison ticks for **{dot_dmg:,}** damage!"

        self.turn += 1

        if self.player_hp <= 0:
            self.player_hp = 0
            for child in self.children:
                child.disabled = True
            await interaction.response.edit_message(embed=await self.get_embed(result + "\n💀 **You were defeated!**"), view=self)
            self.stop()
            return

        await interaction.response.edit_message(embed=await self.get_embed(result), view=self)

    @discord.ui.button(label="Skill 1", style=discord.ButtonStyle.blurple, row=0)
    async def skill1(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._check_user(interaction):
            await interaction.response.send_message("This isn't your turn!", ephemeral=True)
            return
        await self.use_skill(interaction, 0)

    @discord.ui.button(label="Skill 2", style=discord.ButtonStyle.blurple, row=0)
    async def skill2(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._check_user(interaction):
            await interaction.response.send_message("This isn't your turn!", ephemeral=True)
            return
        await self.use_skill(interaction, 1)

    @discord.ui.button(label="Skill 3", style=discord.ButtonStyle.blurple, row=0)
    async def skill3(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._check_user(interaction):
            await interaction.response.send_message("This isn't your turn!", ephemeral=True)
            return
        await self.use_skill(interaction, 2)

    @discord.ui.button(label="Skill 4", style=discord.ButtonStyle.blurple, row=1)
    async def skill4(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._check_user(interaction):
            await interaction.response.send_message("This isn't your turn!", ephemeral=True)
            return
        await self.use_skill(interaction, 3)

    @discord.ui.button(label="Special", style=discord.ButtonStyle.green, row=1)
    async def special(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not self._check_user(interaction):
            await interaction.response.send_message("This isn't your turn!", ephemeral=True)
            return

        from main import RACE_SKILLS
        race = self.player['race']
        level = self.player.get('level', 1)
        special_data = RACE_SKILLS[race]['special']

        if level < special_data['unlock_level']:
            await interaction.response.send_message(f"Special unlocks at level {special_data['unlock_level']}!", ephemeral=True)
            return
        if not self.special_available:
            await interaction.response.send_message("Not ready! Use skills 2 more times.", ephemeral=True)
            return

        best_atk = max(self.player['str'], self.player['mag'])
        raw_sp = int(best_atk * 2.5 * self.player_dmg_mult)

        if random.random() < self.player_evasion:
            result = f"🌫️ Special **{special_data['name']}** hit a mirage — 0 damage!"
            dmg = 0
        else:
            if self.boss_shield > 0:
                tentative = calculate_damage(raw_sp, self.boss['def'] // 2)
                absorbed = min(self.boss_shield, tentative)
                dmg = max(0, tentative - absorbed)
                self.boss_shield = max(0, self.boss_shield - absorbed)
                result = f"🌊 Shield absorbed **{absorbed:,}**! **{special_data['name']}** dealt **{dmg:,}** MASSIVE damage!"
            else:
                dmg = calculate_damage(raw_sp, self.boss['def'] // 2)
                result = f"💫 **{special_data['name']}** dealt **{dmg:,}** MASSIVE damage!"
            self.boss_hp -= dmg
            self.total_damage += dmg
            if self.boss_extra_fire > 0:
                self.boss_hp -= self.boss_extra_fire
                result += f"\n🔥 Blazing Aura deals **{self.boss_extra_fire:,}** fire damage!"
        self.special_available = False
        self.skill_uses = 0
        self.children[4].disabled = True

        if not self.ability_used and self.boss_hp > 0 and self.boss_hp <= self.total_boss_hp * 0.5:
            self.ability_used = True
            result += self._apply_ability()

        if self.boss_hp <= 0:
            if self.boss_rebirth_ready and not self.boss_rebirth_used:
                self.boss_rebirth_used = True
                self.boss_rebirth_ready = False
                self.boss_hp = int(self.total_boss_hp * 0.3)
                result += f"\n🔥 **The Phoenix rises with {self.boss_hp:,} HP!**"
            else:
                for child in self.children:
                    child.disabled = True
                await interaction.response.edit_message(embed=await self.get_embed(result + "\n✅ **Boss defeated!**"), view=self)
                self.stop()
                return

        now_counter = time.time()
        boss_atk = int(self.boss['atk'] * self.boss_atk_mult)
        if now_counter < self.boss_atk_debuff_until:
            boss_atk = int(boss_atk * (1 - self.boss_atk_debuff_pct_skill))

        effective_def = self.player['def']
        if now_counter < self.buff_all_until:
            effective_def = int(effective_def * (1 + self.buff_all_pct))
        if now_counter < self.buff_def_until:
            effective_def = int(effective_def * (1 + self.buff_def_pct))

        if self.boss_stunned:
            result += f"\n\U0001F4AB {self.boss['name']} is stunned and cannot attack!"
            self.boss_stunned = False
            boss_dmg = 0
        elif self.evade_chance > 0 and random.random() < self.evade_chance:
            result += f"\n\U0001F4A8 You dodged {self.boss['name']}'s attack!"
            self.evade_chance = 0
            boss_dmg = 0
        else:
            self.evade_chance = 0
            boss_dmg = calculate_damage(boss_atk, effective_def)
            if self.boss_attacks_twice:
                boss_dmg += calculate_damage(boss_atk, effective_def)
            if self.boss_heals_on_hit and boss_dmg > 0:
                heal = int(boss_dmg * 0.3)
                self.boss_hp = min(self.total_boss_hp, self.boss_hp + heal)
                result += f"\n\U0001FA79 Boss healed **{heal:,}** HP!"
            if self.player_shield_hp > 0:
                absorbed = min(self.player_shield_hp, boss_dmg)
                self.player_shield_hp -= absorbed
                boss_dmg -= absorbed
                if absorbed > 0:
                    result += f"\n\U0001F6E1\uFE0F Shield absorbed **{absorbed:,}** damage!"
            if self.reflect_pct > 0 and boss_dmg > 0:
                reflected = int(boss_dmg * self.reflect_pct)
                self.boss_hp -= reflected
                result += f"\n\U0001F504 Reflected **{reflected:,}** damage back!"
                self.reflect_pct = 0
            self.player_hp -= boss_dmg
            if boss_dmg > 0:
                result += f"\n{self.boss['name']} dealt **{boss_dmg:,}** back!"

        if self.boss_dot_ticks_remaining > 0:
            self.boss_dot_ticks_remaining -= 1
            if self.boss_dot_ticks_remaining > 0:
                dot_dmg = int(self.total_boss_hp * self.boss_dot_pct)
                self.boss_hp -= dot_dmg
                result += f"\n\u2620\uFE0F Poison ticks for **{dot_dmg:,}** damage!"

        self.turn += 1

        if self.player_hp <= 0:
            self.player_hp = 0
            for child in self.children:
                child.disabled = True
            await interaction.response.edit_message(embed=await self.get_embed(result + "\n💀 **You were defeated!**"), view=self)
            self.stop()
            return

        await interaction.response.edit_message(embed=await self.get_embed(result), view=self)

class Raid(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # self.bot.loop.create_task(self.auto_spawn_raids())  # Disabled: suspected cause of Wispbyte false-positive flags

    async def auto_spawn_raids(self):
        await self.bot.wait_until_ready()
        while not self.bot.is_closed():
            await asyncio.sleep(random.randint(3600, 7200))
            for guild in self.bot.guilds:
                active_channel = None
                most_recent = 0
                for channel in guild.text_channels:
                    try:
                        messages = [m async for m in channel.history(limit=10)]
                        if messages:
                            latest = messages[0].created_at.timestamp()
                            if latest > most_recent:
                                most_recent = latest
                                active_channel = channel
                    except:
                        continue

                if active_channel:
                    boss = random.choice(BOSSES)
                    await self.spawn_raid(active_channel, boss, None)

    async def spawn_raid(self, channel, boss, spawner_id, spawner_name=None):
        view = RaidJoinView(boss, spawner_id, channel)

        if spawner_id and spawner_name:
            p = players.search(Player.id == spawner_id)
            if p:
                p = p[0]
                view.players.append({
                    'id': spawner_id,
                    'name': spawner_name,
                    'hp': p['hp'],
                    'str': p['str'],
                    'mag': p['mag'],
                    'def': p['def'],
                    'level': p.get('level', 1),
                    'race': p['race']
                })

        embed = discord.Embed(
            title=f"👹 RAID SPAWNED — {boss['name']}!",
            description=f"**Passive:** {boss['passive']} — *{boss['passive_desc']}*\n\nClick **Enter Raid** to join! Max 5 players.",
            color=0xFF4444)
        embed.add_field(name="<:hp:1530891103379652749> HP", value=f"`{boss['hp']:,}`", inline=True)
        embed.add_field(name="⚔️ ATK", value=f"`{boss['atk']:,}`", inline=True)
        embed.add_field(name="<:def:1530891180173295738> DEF", value=f"`{boss['def']:,}`", inline=True)
        embed.add_field(name="🏆 Tier", value=f"`{TIER_NAMES[boss['tier']]}`", inline=True)
        embed.add_field(name="⏰ Join Timer", value="`5 minutes`", inline=True)
        embed.add_field(name="👥 Max Players", value="`5`", inline=True)
        embed.set_footer(text="Nexworld RPG • A powerful enemy has appeared!")

        msg = await channel.send(embed=embed, view=view)
        view.message = msg

        await asyncio.sleep(300)

        if not view.started:
            if len(view.players) == 0:
                for child in view.children:
                    child.disabled = True
                await msg.edit(
                    embed=discord.Embed(
                        title="❌ Raid Expired",
                        description="No players joined the raid in time!",
                        color=0xFF0000),
                    view=view)
                return

            view.started = True
            for child in view.children:
                child.disabled = True
            await msg.edit(view=view)
            await view.start_raid()

    @commands.command()
    async def raid(self, ctx, action: str = None):
        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)

        if not p:
            await ctx.send(embed=discord.Embed(
                description="❌ You haven't started yet! Use `!start` to begin.",
                color=GOLD))
            return

        p = p[0]

        if action == "spawn" or action is None:
            inv = p.get('inventory', [])
            raid_pass = next((i for i in inv if i['name'] == 'Raid Pass'), None)

            if not raid_pass:
                await ctx.send(embed=discord.Embed(
                    title="❌ No Raid Pass!",
                    description="You need a **Raid Pass** to spawn a raid!\nEarn one by voting: every 2nd `!vote` gives you a Raid Pass.",
                    color=GOLD))
                return

            pass_count = sum(1 for i in inv if i.get('name') == 'Raid Pass')

            class ConfirmRaidView(discord.ui.View):
                def __init__(self_inner):
                    super().__init__(timeout=30)
                    self_inner.used = False
                    self_inner.message = None

                async def interaction_check(self_inner, interaction: discord.Interaction):
                    if interaction.user.id != ctx.author.id:
                        await interaction.response.send_message("This isn't your raid!", ephemeral=True)
                        return False
                    return True

                @discord.ui.button(label="✔️ Yes", style=discord.ButtonStyle.green)
                async def confirm(self_inner, interaction: discord.Interaction, button: discord.ui.Button):
                    if self_inner.used:
                        await interaction.response.send_message("Already started!", ephemeral=True)
                        return
                    self_inner.used = True
                    fresh = players.search(Player.id == user_id)
                    fresh_inv = fresh[0].get('inventory', []) if fresh else []
                    fresh_pass = next((i for i in fresh_inv if i.get('name') == 'Raid Pass'), None)
                    if not fresh_pass:
                        await interaction.response.edit_message(
                            embed=discord.Embed(description="❌ You no longer have a Raid Pass.", color=GOLD),
                            view=None)
                        self_inner.stop()
                        return
                    new_inv = [i for i in fresh_inv if i.get('uid') != fresh_pass.get('uid')]
                    players.update({'inventory': new_inv}, Player.id == user_id)
                    boss = random.choice(BOSSES)
                    await interaction.response.edit_message(
                        embed=discord.Embed(description=f"🔮 Summoning **{boss['name']}**!", color=GOLD),
                        view=None)
                    self_inner.stop()
                    await self.spawn_raid(ctx.channel, boss, user_id, ctx.author.name)

                @discord.ui.button(label="❌ No", style=discord.ButtonStyle.red)
                async def cancel(self_inner, interaction: discord.Interaction, button: discord.ui.Button):
                    self_inner.used = True
                    await interaction.response.edit_message(
                        embed=discord.Embed(description="Raid cancelled.", color=GOLD),
                        view=None)
                    self_inner.stop()

                async def on_timeout(self_inner):
                    if self_inner.message and not self_inner.used:
                        try:
                            await self_inner.message.edit(
                                embed=discord.Embed(description="⏰ Raid prompt expired. No pass was used.", color=GOLD),
                                view=None)
                        except Exception:
                            pass

            embed = discord.Embed(
                title="⚔️ Summon a Raid?",
                description=f"1x Raid Pass will be used (you have **{pass_count}**).\nA random boss will spawn in this channel!\nOther players can join for 5 minutes.",
                color=GOLD)
            confirm_view = ConfirmRaidView()
            confirm_view.message = await ctx.send(embed=embed, view=confirm_view)

async def setup(bot):
    await bot.add_cog(Raid(bot))