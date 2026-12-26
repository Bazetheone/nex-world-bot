import discord
from discord.ext import commands
from db import players, Player, generate_item_uid
import random
import asyncio
import time
from main import NC_ICON, SS_ICON

GOLD = 0xFFD700

from rarity import RARITY_ICONS as _SHARED_RARITY_ICONS
RARITY_ICONS = _SHARED_RARITY_ICONS

active_battles = set()

# Arc unlocks are based on clearing enemies, not reaching a level. These ranges
# reflect the level a normally progressing player is likely to have on arrival.
REALISTIC_ARC_LEVEL_RANGES = {
    1: (1, 4), 2: (4, 8), 3: (8, 12), 4: (12, 16),
    5: (16, 22), 6: (22, 29), 7: (29, 36), 8: (36, 44),
    9: (44, 52), 10: (52, 62), 11: (62, 72), 12: (72, 84),
    13: (84, 96), 14: (96, 110), 15: (110, 126), 16: (126, 145),
    17: (145, 165), 18: (165, 190), 19: (190, 220), 20: (220, 260),
}


def get_arc_level_range(arc_num, arc_data):
    return REALISTIC_ARC_LEVEL_RANGES.get(arc_num, arc_data.get("level_range", (1, 1)))


def scale_enemy_for_level(enemy, arc_data, player_level):
    """Bring legacy enemy stats in line with the player's actual level."""
    designed_range = arc_data.get("level_range", (1, 1))
    designed_level = max(1, sum(designed_range) / 2)
    level = max(1, int(player_level))
    scale = min(1.0, max(0.45, (level / designed_level) ** 0.75))
    scaled = dict(enemy)
    for stat in ("hp", "atk", "def"):
        scaled[stat] = max(1, int(enemy[stat] * scale))
    return scaled


def exp_required(level):
    from main import exp_required as _exp_required
    return _exp_required(level)

def calculate_damage(atk, def_stat):
    base = max(1, atk - def_stat // 2)
    return int(base * random.uniform(0.85, 1.15))

def get_skill_name(race, skill_index, level):
    from main import RACE_SKILLS
    skill = RACE_SKILLS[race]["skills"][skill_index]
    for i in range(len(skill["evo_levels"]) - 1, -1, -1):
        if level >= skill["evo_levels"][i]:
            return skill["evolutions"][i]
    return skill["evolutions"][0]

def get_stat_increase(level):
    from main import get_stat_increase as gsi
    return gsi(level)

def apply_level_up(p, user_id):
    current_exp = p.get('exp', 0)
    current_level = p.get('level', 1)
    leveled_up = False
    old_level = current_level
    hp = p.get('hp', 100)
    str_ = p.get('str', 10)
    mag = p.get('mag', 10)
    def_ = p.get('def', 10)

    from main import get_points_for_level
    points_gained = 0
    while current_exp >= exp_required(current_level):
        current_exp -= exp_required(current_level)
        current_level += 1
        points_gained += get_points_for_level(current_level)
        leveled_up = True

    if leveled_up:
        current_unspent = p.get('unspent_points', 0) + points_gained
        players.update({
            'exp': current_exp,
            'level': current_level,
            'unspent_points': current_unspent
        }, Player.id == user_id)

    return leveled_up, old_level, current_level, points_gained

BATTLE_EXP_MULTIPLIER = 2.0

NEXITE_ICON = "<:nexite:1567658459342831636>"
NEXITE_DROPS = {
    'Common': (0, 1), 'Uncommon': (1, 1), 'Rare': (1, 2), 'Epic': (2, 3),
    'Legendary': (3, 5), 'Mythic': (5, 8), 'Mythical': (5, 8),
    'Godly': (8, 12), 'Divine': (12, 16), 'Celestial': (16, 20),
}

def roll_nexite(rarity):
    low, high = NEXITE_DROPS.get(rarity, (0, 1))
    return random.randint(low, high)

class BattleView(discord.ui.View):
    def __init__(self, ctx, player_data, enemy, arc_num, enemy_num):
        super().__init__(timeout=50)
        self.ctx = ctx
        self.user_id = str(ctx.author.id)
        self.player_data = player_data
        self.enemy = enemy
        self.arc_num = arc_num
        self.enemy_num = enemy_num
        self.player_hp = player_data['hp']
        self.enemy_hp = enemy['hp']
        self.skill_uses = 0
        self.special_available = True
        self.battle_ended = False
        self.turn = 1
        self.message = None
        self.shield_hp = 0
        self.buff_all_pct = 0
        self.buff_all_until = 0
        self.buff_str_pct = 0
        self.buff_str_until = 0
        self.buff_def_pct = 0
        self.buff_def_until = 0
        self.reflect_pct = 0
        self.evade_chance = 0
        self.enemy_atk_debuff_pct = 0
        self.enemy_atk_debuff_until = 0
        self.enemy_def_debuff_pct = 0
        self.enemy_stunned = False
        self.enemy_dot_pct = 0
        self.enemy_dot_ticks_remaining = 0

        from main import RACE_SKILLS
        race = player_data['race']
        level = player_data.get('level', 1)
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

    def stop(self):
        active_battles.discard(self.user_id)
        super().stop()

    async def on_timeout(self):
        active_battles.discard(self.user_id)
        if self.message:
            try:
                await self.message.edit(
                    embed=discord.Embed(title="⏰ Battle Timed Out!", description="You took too long to act!", color=GOLD),
                    view=None)
            except Exception:
                pass

    def get_hp_bar(self, current, maximum, length=10):
        filled = max(0, min(length, int((current / maximum) * length)))
        return f"`[{'█' * filled}{'░' * (length - filled)}]` {current:,}/{maximum:,}"

    async def get_embed(self, result_text=""):
        embed = discord.Embed(
            title=f"⚔️ {self.ctx.author.name} vs {self.enemy['name']}",
            color=GOLD)
        embed.add_field(
            name=f"👤 {self.ctx.author.name}",
            value=f"<:hp:1530891103379652749> {self.get_hp_bar(self.player_hp, self.player_data['hp'])}",
            inline=False)
        embed.add_field(
            name=f"{RARITY_ICONS.get(self.enemy['rarity'], '⚪')} {self.enemy['name']} `{self.enemy['rarity']}`",
            value=f"<:hp:1530891103379652749> {self.get_hp_bar(self.enemy_hp, self.enemy['hp'])}",
            inline=False)
        embed.add_field(name="🔄 Turn", value=f"`{self.turn}`", inline=True)
        embed.add_field(name="⚡ Skill Uses", value=f"`{self.skill_uses}`", inline=True)
        if result_text:
            embed.add_field(name="📋 Result", value=result_text, inline=False)
        embed.set_footer(text="Nexworld RPG • Your fate has been decided")
        return embed

    async def check_user(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your battle!", ephemeral=True)
            return False
        return True

    async def disable_all(self):
        for child in self.children:
            child.disabled = True

    @discord.ui.button(label="Skill 1", style=discord.ButtonStyle.blurple, row=0)
    async def skill1(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_user(interaction) or self.battle_ended:
            return
        await self.use_skill(interaction, 0)

    @discord.ui.button(label="Skill 2", style=discord.ButtonStyle.blurple, row=0)
    async def skill2(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_user(interaction) or self.battle_ended:
            return
        await self.use_skill(interaction, 1)

    @discord.ui.button(label="Skill 3", style=discord.ButtonStyle.blurple, row=0)
    async def skill3(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_user(interaction) or self.battle_ended:
            return
        await self.use_skill(interaction, 2)

    @discord.ui.button(label="Skill 4", style=discord.ButtonStyle.blurple, row=1)
    async def skill4(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_user(interaction) or self.battle_ended:
            return
        await self.use_skill(interaction, 3)

    @discord.ui.button(label="Special", style=discord.ButtonStyle.green, row=1)
    async def special_move(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_user(interaction) or self.battle_ended:
            return

        from main import RACE_SKILLS
        race = self.player_data['race']
        level = self.player_data.get('level', 1)
        special = RACE_SKILLS[race]['special']

        if level < special['unlock_level']:
            await interaction.response.send_message(f"Unlocks at level {special['unlock_level']}!", ephemeral=True)
            return
        if not self.special_available:
            await interaction.response.send_message("Not ready! Use skills 2 more times.", ephemeral=True)
            return

        from main import get_special_effect
        now = time.time()
        str_bonus_sp = 100 if now < self.player_data.get('buff_str_boost_until', 0) else 0
        def_bonus_sp = 100 if now < self.player_data.get('buff_def_boost_until', 0) else 0
        best_atk = max(self.player_data['str'] + str_bonus_sp, self.player_data['mag'] + str_bonus_sp)
        special_buff_mult = 1.0
        if time.time() < self.buff_all_until:
            special_buff_mult += self.buff_all_pct
        if time.time() < self.buff_str_until:
            special_buff_mult += self.buff_str_pct
        best_atk = int(best_atk * special_buff_mult)

        sp_effect = get_special_effect(race)
        from stats import scale_effect
        sp_effect = scale_effect(sp_effect, self.player_data.get('magic_power', 0))
        self.special_available = False
        self.skill_uses = 0
        self.children[4].disabled = True

        if sp_effect and sp_effect.get('type') == 'heal_and_damage':
            max_hp = self.player_data['hp']
            heal = int(max_hp * sp_effect.get('heal_pct', 0.3))
            self.player_hp = min(max_hp, self.player_hp + heal)
            dmg = calculate_damage(int(best_atk * sp_effect.get('dmg_mult', 2.5)), self.enemy['def'] // 2)
            self.enemy_hp -= dmg
            result = f"💫 **{special['name']}** healed **{heal:,}** HP and dealt **{dmg:,}** MASSIVE damage!"
        else:
            dmg = calculate_damage(int(best_atk * 2.5), self.enemy['def'] // 2)
            self.enemy_hp -= dmg
            result = f"💫 **{special['name']}** dealt **{dmg:,}** MASSIVE damage!"

        if self.enemy_hp <= 0:
            self.enemy_hp = 0
            self.battle_ended = True
            await self.disable_all()
            await interaction.response.edit_message(embed=await self.get_embed(result), view=self)
            await self.end_battle(interaction, won=True)
            return

        enemy_dmg = calculate_damage(self.enemy['atk'], self.player_data['def'] + def_bonus_sp)
        self.player_hp -= enemy_dmg
        result += f"\n{self.enemy['name']} hit back for **{enemy_dmg:,}**!"
        self.turn += 1

        if self.player_hp <= 0:
            self.player_hp = 0
            self.battle_ended = True
            await self.disable_all()
            await interaction.response.edit_message(embed=await self.get_embed(result), view=self)
            await self.end_battle(interaction, won=False)
            return

        await interaction.response.edit_message(embed=await self.get_embed(result), view=self)

    @discord.ui.button(label="Potion", emoji="<:potion:1530891401053737121>", style=discord.ButtonStyle.grey, row=2)
    async def use_potion(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_user(interaction) or self.battle_ended:
            return

        user_id = str(self.ctx.author.id)
        fresh = players.search(Player.id == user_id)
        if not fresh:
            return
        inv = fresh[0].get('inventory', [])

        potion_priority = ["Large HP Potion", "Medium HP Potion", "Small HP Potion"]
        heal_pct = {"Small HP Potion": 0.15, "Medium HP Potion": 0.30, "Large HP Potion": 0.50}

        used = None
        for pname in potion_priority:
            for item in inv:
                if item.get('name') == pname:
                    used = item
                    break
            if used:
                break

        if not used:
            await interaction.response.send_message("❌ No HP potions in your inventory!", ephemeral=True)
            return

        inv.remove(used)
        players.update({'inventory': inv}, Player.id == user_id)

        max_hp = self.player_data['hp']
        heal = int(max_hp * heal_pct[used['name']])
        self.player_hp = min(max_hp, self.player_hp + heal)

        result = f"🧪 Used **{used['name']}**! Restored **{heal:,}** HP!"

        now2 = time.time()
        def_bonus_pt = 100 if now2 < self.player_data.get('buff_def_boost_until', 0) else 0
        enemy_dmg = calculate_damage(self.enemy['atk'], self.player_data['def'] + def_bonus_pt)
        self.player_hp -= enemy_dmg
        result += f"\n{self.enemy['name']} hit back for **{enemy_dmg:,}**!"
        self.turn += 1

        if self.player_hp <= 0:
            self.player_hp = 0
            self.battle_ended = True
            await self.disable_all()
            await interaction.response.edit_message(embed=await self.get_embed(result), view=self)
            await self.end_battle(interaction, won=False)
            return

        await interaction.response.edit_message(embed=await self.get_embed(result), view=self)

    @discord.ui.button(label="🏃 Flee", style=discord.ButtonStyle.red, row=2)
    async def flee(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self.check_user(interaction) or self.battle_ended:
            return
        self.battle_ended = True
        await self.disable_all()
        await interaction.response.edit_message(
            embed=discord.Embed(title="🏃 Fled!", description="You escaped. No rewards.", color=GOLD),
            view=self)
        self.stop()

    async def use_skill(self, interaction, skill_index):
        from main import get_skill_effect
        now = time.time()
        str_bonus = 100 if now < self.player_data.get('buff_str_boost_until', 0) else 0
        def_bonus = 100 if now < self.player_data.get('buff_def_boost_until', 0) else 0
        base_atk = max(self.player_data['str'] + str_bonus, self.player_data['mag'] + str_bonus)
        atk_mult = 1.0
        if now < self.buff_all_until:
            atk_mult += self.buff_all_pct
        if now < self.buff_str_until:
            atk_mult += self.buff_str_pct
        best_atk = int(base_atk * atk_mult)

        race = self.player_data['race']
        level = self.player_data.get('level', 1)
        skill_name = get_skill_name(race, skill_index, level)
        effect = get_skill_effect(race, skill_index, level)
        from stats import scale_effect
        effect = scale_effect(effect, self.player_data.get('magic_power', 0))
        self.skill_uses += 1

        try:
            from cogs.shop import get_equipped_pet_passive, get_passive_value
        except ImportError:
            get_equipped_pet_passive = lambda p: (None, None)
            get_passive_value = lambda n, k=None: 0.0
        passive_name, _ = get_equipped_pet_passive(self.player_data)
        if passive_name in ('Critical Eye',) and random.random() < get_passive_value(passive_name, '%'):
            best_atk = int(best_atk * 1.5)

        if not effect or effect.get('type') == 'damage':
            mult = effect.get('dmg_mult', 1.4) if effect else 1.4
            dmg = calculate_damage(int(best_atk * mult), self.enemy['def'])
            self.enemy_hp -= dmg
            result = f"✨ **{skill_name}** dealt **{dmg:,}** damage!"

        elif effect.get('type') == 'heal':
            max_hp = self.player_data['hp']
            heal = int(max_hp * effect.get('heal_pct', 0.2))
            self.player_hp = min(max_hp, self.player_hp + heal)
            result = f"✨ **{skill_name}** healed **{heal:,}** HP!"

        elif effect.get('type') == 'buff_self':
            pct = effect.get('pct', 0.2)
            duration = effect.get('duration', 2)
            now2 = time.time()
            until = now2 + (duration * 40)
            if effect.get('stat') == 'all':
                self.buff_all_until = until
                self.buff_all_pct = pct
            elif effect.get('stat') == 'str':
                self.buff_str_until = until
                self.buff_str_pct = pct
            elif effect.get('stat') == 'def':
                self.buff_def_until = until
                self.buff_def_pct = pct
            result = f"✨ **{skill_name}** boosted your {effect.get('stat')} by {int(pct*100)}%!"

        elif effect.get('type') == 'reflect':
            self.reflect_pct = effect.get('reflect_pct', 0.25)
            result = f"✨ **{skill_name}** readies a counter for {int(self.reflect_pct*100)}% reflect damage!"

        elif effect.get('type') == 'damage_self_cost':
            mult = effect.get('dmg_mult', 1.8)
            dmg = calculate_damage(int(best_atk * mult), self.enemy['def'])
            self.enemy_hp -= dmg
            hp_cost = int(self.player_data['hp'] * effect.get('hp_cost_pct', 0.05))
            self.player_hp = max(1, self.player_hp - hp_cost)
            result = f"✨ **{skill_name}** dealt **{dmg:,}** damage, costing you **{hp_cost:,}** HP!"

        elif effect.get('type') == 'hybrid_damage':
            mult = effect.get('dmg_mult', 1.5)
            hybrid_atk = int(self.player_data['str'] * 1.25)
            dmg = calculate_damage(int(hybrid_atk * mult), self.enemy['def'])
            self.enemy_hp -= dmg
            result = f"✨ **{skill_name}** dealt **{dmg:,}** hybrid damage!"

        elif effect.get('type') == 'first_strike_damage':
            mult = effect.get('dmg_mult', 1.6)
            if self.turn == 1:
                mult += effect.get('bonus_mult', 0.5)
            dmg = calculate_damage(int(best_atk * mult), self.enemy['def'])
            self.enemy_hp -= dmg
            result = f"✨ **{skill_name}** dealt **{dmg:,}** damage!" + (" (First strike bonus!)" if self.turn == 1 else "")

        elif effect.get('type') == 'damage_and_debuff':
            mult = effect.get('dmg_mult', 1.2)
            dmg = calculate_damage(int(best_atk * mult), self.enemy['def'])
            self.enemy_hp -= dmg
            pct = effect.get('pct', 0.15)
            duration = effect.get('duration', 2)
            self.enemy_atk_debuff_pct = pct
            self.enemy_atk_debuff_until = time.time() + (duration * 40)
            result = f"✨ **{skill_name}** dealt **{dmg:,}** damage and weakened the enemy's ATK by {int(pct*100)}%!"

        elif effect.get('type') == 'evade':
            self.evade_chance = effect.get('chance', 0.3)
            result = f"✨ **{skill_name}** heightens your reflexes! {int(self.evade_chance*100)}% chance to dodge the next attack!"

        elif effect.get('type') == 'dot':
            pct = effect.get('pct', 0.05)
            ticks = effect.get('ticks', 3)
            self.enemy_dot_pct = pct
            self.enemy_dot_ticks_remaining = ticks
            dmg = int(self.enemy['hp'] * pct)
            self.enemy_hp -= dmg
            result = f"✨ **{skill_name}** poisoned the enemy for **{dmg:,}** damage now, ticking for {ticks-1} more turns!"

        elif effect.get('type') == 'debuff_enemy':
            pct = effect.get('pct', 0.15)
            duration = effect.get('duration', 3)
            stat = effect.get('stat', 'def')
            if stat == 'def':
                self.enemy_def_debuff_pct = pct
            else:
                self.enemy_atk_debuff_pct = pct
                self.enemy_atk_debuff_until = time.time() + (duration * 40)
            result = f"✨ **{skill_name}** weakened the enemy's {stat.upper()} by {int(pct*100)}%!"

        elif effect.get('type') == 'damage_and_stun':
            mult = effect.get('dmg_mult', 1.3)
            dmg = calculate_damage(int(best_atk * mult), self.enemy['def'])
            self.enemy_hp -= dmg
            stunned = random.random() < effect.get('stun_chance', 0.2)
            if stunned:
                self.enemy_stunned = True
            result = f"✨ **{skill_name}** dealt **{dmg:,}** damage!" + (" The enemy is stunned!" if stunned else "")

        elif effect.get('type') == 'execute_low_hp':
            missing_pct = 1 - (self.player_hp / self.player_data['hp'])
            mult = effect.get('dmg_mult', 1.5) + (missing_pct * effect.get('bonus_per_missing_pct', 1.5))
            dmg = calculate_damage(int(best_atk * mult), self.enemy['def'])
            self.enemy_hp -= dmg
            result = f"✨ **{skill_name}** dealt **{dmg:,}** damage!"

        elif effect.get('type') == 'heal_and_damage':
            max_hp = self.player_data['hp']
            heal = int(max_hp * effect.get('heal_pct', 0.2))
            self.player_hp = min(max_hp, self.player_hp + heal)
            dmg = calculate_damage(int(best_atk * effect.get('dmg_mult', 1.0)), self.enemy['def'])
            self.enemy_hp -= dmg
            result = f"✨ **{skill_name}** healed **{heal:,}** HP and dealt **{dmg:,}** damage!"

        elif effect.get('type') == 'shield':
            shield_amt = int(self.player_data['hp'] * effect.get('shield_pct', 0.2))
            self.shield_hp = getattr(self, 'shield_hp', 0) + shield_amt
            result = f"✨ **{skill_name}** granted a **{shield_amt:,}** HP shield!"

        elif effect.get('type') == 'pierce_damage':
            reduced_def = int(self.enemy['def'] * (1 - effect.get('def_ignore_pct', 0.3)))
            dmg = calculate_damage(int(best_atk * effect.get('dmg_mult', 1.8)), reduced_def)
            self.enemy_hp -= dmg
            result = f"✨ **{skill_name}** pierced defenses and dealt **{dmg:,}** damage!"

        else:
            dmg = calculate_damage(int(best_atk * 1.4), self.enemy['def'])
            self.enemy_hp -= dmg
            result = f"✨ **{skill_name}** dealt **{dmg:,}** damage!"

        if not self.special_available and self.skill_uses >= 2:
            self.special_available = True
            from main import RACE_SKILLS
            special = RACE_SKILLS[race]['special']
            if level >= special['unlock_level']:
                self.children[4].disabled = False

        if self.enemy_hp <= 0:
            self.enemy_hp = 0
            self.battle_ended = True
            await self.disable_all()
            await interaction.response.edit_message(embed=await self.get_embed(result), view=self)
            await self.end_battle(interaction, won=True)
            return

        now2 = time.time()
        effective_def = self.player_data['def'] + def_bonus
        def_mult = 1.0
        if now2 < self.buff_all_until:
            def_mult += self.buff_all_pct
        if now2 < self.buff_def_until:
            def_mult += self.buff_def_pct
        effective_def = int(effective_def * def_mult)

        enemy_atk = self.enemy['atk']
        if now2 < self.enemy_atk_debuff_until:
            enemy_atk = int(enemy_atk * (1 - self.enemy_atk_debuff_pct))

        if self.enemy_stunned:
            result += f"\n💫 {self.enemy['name']} is stunned and cannot attack!"
            self.enemy_stunned = False
        elif self.evade_chance > 0 and random.random() < self.evade_chance:
            result += f"\n💨 You dodged {self.enemy['name']}'s attack!"
            self.evade_chance = 0
        else:
            self.evade_chance = 0
            enemy_dmg = calculate_damage(enemy_atk, effective_def)
            if self.shield_hp > 0:
                absorbed = min(self.shield_hp, enemy_dmg)
                self.shield_hp -= absorbed
                enemy_dmg -= absorbed
                if absorbed > 0:
                    result += f"\n🛡️ Shield absorbed **{absorbed:,}** damage!"
            if self.reflect_pct > 0 and enemy_dmg > 0:
                reflected = int(enemy_dmg * self.reflect_pct)
                self.enemy_hp -= reflected
                result += f"\n🔄 Reflected **{reflected:,}** damage back!"
                self.reflect_pct = 0
            self.player_hp -= enemy_dmg
            if enemy_dmg > 0:
                result += f"\n{self.enemy['name']} hit back for **{enemy_dmg:,}**!"

        if self.enemy_dot_ticks_remaining > 0:
            self.enemy_dot_ticks_remaining -= 1
            if self.enemy_dot_ticks_remaining > 0:
                dot_dmg = int(self.enemy['hp'] * self.enemy_dot_pct)
                self.enemy_hp -= dot_dmg
                result += f"\n☠️ Poison ticks for **{dot_dmg:,}** damage!"

        self.turn += 1

        if self.enemy_hp <= 0:
            self.enemy_hp = 0
            self.battle_ended = True
            await self.disable_all()
            await interaction.response.edit_message(embed=await self.get_embed(result), view=self)
            await self.end_battle(interaction, won=True)
            return

        if self.player_hp <= 0:
            self.player_hp = 0
            self.battle_ended = True
            await self.disable_all()
            await interaction.response.edit_message(embed=await self.get_embed(result), view=self)
            await self.end_battle(interaction, won=False)
            return

        await interaction.response.edit_message(embed=await self.get_embed(result), view=self)

    async def end_battle(self, interaction, won):
        from main import ARCS
        user_id = str(self.ctx.author.id)
        p = players.search(Player.id == user_id)
        if not p:
            return
        p = p[0]

        if won:
            from stats import weekend_exp_multiplier
            exp_gain = int(random.randint(*self.enemy['exp']) * BATTLE_EXP_MULTIPLIER * weekend_exp_multiplier())
            coins_gain = random.randint(*self.enemy['coins'])

            if time.time() < p.get('buff_exp_boost_until', 0):
                exp_gain = int(exp_gain * p.get('buff_exp_boost_mult', 2.0))

            new_exp = p.get('exp', 0) + exp_gain
            new_coins = p.get('nexcoins', 0) + coins_gain

            nexite_gain = roll_nexite(self.enemy.get('rarity'))
            players.update({'exp': new_exp, 'nexcoins': new_coins, 'nexite': p.get('nexite', 0) + nexite_gain}, Player.id == user_id)

            fresh_p = players.search(Player.id == user_id)[0]
            leveled_up, old_level, new_level, points_gained = apply_level_up(fresh_p, user_id)

            arc_data = ARCS[self.arc_num]
            total_enemies = len(arc_data['enemies'])
            next_enemy = self.enemy_num + 1
            current_arc = self.arc_num
            arc_unlocked = False

            if next_enemy > total_enemies:
                next_arc = self.arc_num + 1
                if next_arc in ARCS:
                    current_arc = next_arc
                    next_enemy = 1
                    arc_unlocked = True

            if self.enemy_num >= p.get('current_enemy', 1) and self.arc_num == p.get('current_arc', 1):
                players.update({'current_arc': current_arc, 'current_enemy': next_enemy}, Player.id == user_id)

            item_drop = None
            drop_chance = p.get('buff_luck_chance', 0.55) if time.time() < p.get('buff_luck_until', 0) else 0.3
            if random.random() < drop_chance:
                item_drop = self.enemy.get('drop')
                if item_drop:
                    fresh_p2 = players.search(Player.id == user_id)[0]
                    inv = fresh_p2.get('inventory', [])
                    drop_items = [i for i in inv if i['uid'].startswith('D')]
                    uid = generate_item_uid()
                    inv.append({'uid': uid, 'name': item_drop, 'rarity': self.enemy['rarity'], 'type': 'drop'})
                    players.update({'inventory': inv}, Player.id == user_id)

            rarity_icon = RARITY_ICONS.get(self.enemy['rarity'], '⚪')
            embed = discord.Embed(
                title=f"⚔️ {self.ctx.author.name} vs {self.enemy['name']}",
                color=0x00FF00)
            embed.add_field(
                name=f"👤 {self.ctx.author.name}",
                value=f"<:hp:1530891103379652749> {self.get_hp_bar(self.player_hp, self.player_data['hp'])}",
                inline=False)
            embed.add_field(
                name=f"{rarity_icon} {self.enemy['name']} `{self.enemy['rarity']}`",
                value=f"<:hp:1530891103379652749> {self.get_hp_bar(0, self.enemy['hp'])}",
                inline=False)
            embed.add_field(name="🔄 Turns", value=f"`{self.turn}`", inline=True)
            embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
            embed.add_field(
                name=f"✅ {self.enemy['name']} Defeated — Rewards",
                value=f"{NC_ICON} `+{coins_gain:,}` Nexcoins  •  🔮 `+{exp_gain:,}` EXP" + (f"  •  {NEXITE_ICON} `+{nexite_gain}` Nexite" if nexite_gain else ""),
                inline=False)

            if item_drop:
                embed.add_field(name="🎁 Drop", value=f"**{item_drop}** `{self.enemy['rarity']}`", inline=False)

            if leveled_up:
                embed.add_field(
                    name="⬆️ LEVEL UP",
                    value=f"**{old_level} → {new_level}** • `+{points_gained}` pts to assign (`!assign`)",
                    inline=False)

            if arc_unlocked:
                embed.add_field(
                    name="🔓 New Arc Unlocked",
                    value=f"**Arc {current_arc} — {ARCS[current_arc]['name']}**\nUse `!arc {current_arc}` to explore",
                    inline=False)
            else:
                embed.add_field(name="➡️ Next", value=f"`!battle {next_enemy}`", inline=True)

            embed.set_footer(text="Nexworld RPG • Your fate has been decided")
            await self.message.edit(embed=embed, view=discord.ui.View())

        else:
            consolation = random.randint(200, 300)
            new_coins = p.get('nexcoins', 0) + consolation
            players.update({'nexcoins': new_coins}, Player.id == user_id)

            rarity_icon = RARITY_ICONS.get(self.enemy['rarity'], '⚪')
            embed = discord.Embed(
                title=f"⚔️ {self.ctx.author.name} vs {self.enemy['name']}",
                color=0xFF0000)
            embed.add_field(
                name=f"👤 {self.ctx.author.name}",
                value=f"<:hp:1530891103379652749> {self.get_hp_bar(0, self.player_data['hp'])}",
                inline=False)
            embed.add_field(
                name=f"{rarity_icon} {self.enemy['name']} `{self.enemy['rarity']}`",
                value=f"<:hp:1530891103379652749> {self.get_hp_bar(self.enemy_hp, self.enemy['hp'])}",
                inline=False)
            embed.add_field(name="🔄 Turns", value=f"`{self.turn}`", inline=True)
            embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
            embed.add_field(
                name=f"💀 Defeated by {self.enemy['name']}",
                value=f"{NC_ICON} `+{consolation:,}` Nexcoins consolation\n💡 Try a past arc with `!arc` to grind up first",
                inline=False)
            embed.set_footer(text="Nexworld RPG • Your fate has been decided")
            await self.message.edit(embed=embed, view=discord.ui.View())

        self.stop()

class Battle(commands.Cog, name="Battle"):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="arc")
    async def arc(self, ctx, arc_num: int = None):
        from main import ARCS
        user_id = str(ctx.author.id)
        p = players.search(Player.id == user_id)

        if not p:
            await ctx.send(embed=discord.Embed(description="❌ Use `!start` to begin!", color=GOLD))
            return

        p = p[0]
        current_arc = p.get('current_arc', 1)

        if arc_num is None:
            embed = discord.Embed(title="🗺️ Nexworld — Arcs", color=GOLD)
            embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
            for num, arc_data in ARCS.items():
                status = "✅" if num <= current_arc else "🔒"
                lvl = get_arc_level_range(num, arc_data)
                embed.add_field(
                    name=f"{status} Arc {num} — {arc_data['name']}",
                    value=f"Levels `{lvl[0]}-{lvl[1]}` • `{len(arc_data['enemies'])}` enemies",
                    inline=False)
            embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
            embed.set_footer(text="Use !arc <number> to view enemies • Nexworld RPG")
            await ctx.send(embed=embed)
            return

        if arc_num not in ARCS:
            await ctx.send(embed=discord.Embed(description=f"❌ Arc {arc_num} doesn't exist!", color=GOLD))
            return

        if arc_num > current_arc:
            await ctx.send(embed=discord.Embed(
                description=f"🔒 Arc {arc_num} locked! Complete Arc {arc_num - 1} first.",
                color=GOLD))
            return

        players.update({'selected_arc': arc_num}, Player.id == user_id)

        arc_data = ARCS[arc_num]
        current_enemy = p.get('current_enemy', 1) if arc_num == current_arc else len(arc_data['enemies']) + 1

        embed = discord.Embed(
            title=f"Arc {arc_num} — {arc_data['name']}",
            description=f"Level Range: `{get_arc_level_range(arc_num, arc_data)[0]}-{get_arc_level_range(arc_num, arc_data)[1]}`\n✅ **Arc {arc_num} selected** — `!battle <number>` will fight here.",
            color=GOLD)
        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)

        for enemy in arc_data['enemies']:
            display_enemy = scale_enemy_for_level(enemy, arc_data, p.get('level', 1))
            if arc_num < current_arc or (arc_num == current_arc and enemy['id'] < current_enemy):
                status = "✅"
            elif arc_num == current_arc and enemy['id'] == current_enemy:
                status = "⚔️ Current"
            else:
                status = "🔒"
            embed.add_field(
                name=f"{status} {enemy['id']}. {enemy['name']} — {RARITY_ICONS.get(enemy['rarity'], '⚪')} `{enemy['rarity']}`",
                value=f"❤️ `{display_enemy['hp']:,}` • ⚔️ `{display_enemy['atk']:,}` • 🛡️ `{display_enemy['def']:,}` • 🎁 `{display_enemy['drop']}`",
                inline=False)

        embed.add_field(name="━━━━━━━━━━━━━━━━━━━━━━", value="** **", inline=False)
        embed.set_footer(text="Use !battle <number> to fight • Nexworld RPG")
        await ctx.send(embed=embed)

    @commands.command(name="battle", aliases=["b"])
    @commands.cooldown(1, 1, commands.BucketType.user)
    async def battle(self, ctx, enemy_num: int = None):
        from main import ARCS
        user_id = str(ctx.author.id)

        if user_id in active_battles:
            await ctx.send(embed=discord.Embed(
                description="❌ You're already in a battle! Finish your current fight first.",
                color=GOLD))
            return

        p = players.search(Player.id == user_id)

        if not p:
            await ctx.send(embed=discord.Embed(description="❌ Use `!start` to begin!", color=GOLD))
            return

        p = p[0]

        if enemy_num is None:
            await ctx.send(embed=discord.Embed(
                description="Usage: `!battle <number>`\nCheck `!arc` for available enemies.",
                color=GOLD))
            return

        current_arc = p.get('current_arc', 1)
        current_enemy = p.get('current_enemy', 1)
        selected_arc = p.get('selected_arc', current_arc)
        if selected_arc not in ARCS or selected_arc > current_arc:
            selected_arc = current_arc
        arc_data = ARCS.get(selected_arc)

        if not arc_data:
            await ctx.send(embed=discord.Embed(description="❌ No arc found!", color=GOLD))
            return

        if selected_arc == current_arc and enemy_num > current_enemy:
            await ctx.send(embed=discord.Embed(
                description=f"🔒 Enemy {enemy_num} locked! Defeat enemy {current_enemy} first.",
                color=GOLD))
            return

        enemy = next((e for e in arc_data['enemies'] if e['id'] == enemy_num), None)

        if not enemy:
            await ctx.send(embed=discord.Embed(
                description=f"❌ Enemy {enemy_num} not found!\nUse `!arc {selected_arc}` to see enemies.",
                color=GOLD))
            return

        active_battles.add(user_id)
        enemy = scale_enemy_for_level(enemy, arc_data, p.get('level', 1))
        from stats import build_battle_player
        view = BattleView(ctx, build_battle_player(p), enemy, selected_arc, enemy_num)
        embed = await view.get_embed()
        msg = await ctx.send(embed=embed, view=view)
        view.message = msg

async def setup(bot):
    await bot.add_cog(Battle(bot))