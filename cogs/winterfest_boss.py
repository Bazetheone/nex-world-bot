import os
import time
import discord
from discord.ext import commands
from db import players, Player
from cogs.winterfest import (today, get_wf, ICE, SF_ICON, NC_ICON, NX_ICON,
                             EVENT_START, EVENT_END)
from cogs.battle import BattleView, active_battles
from stats import build_battle_player

BOSS_NAME = "X-Boss, the Winter Tyrant"
BOSS_HP = 2000000
BOSS_ATK = 150
BOSS_DEF = 12000      # the boss never has more DEF than this
BOSS_DEF_MIN = 20
DEF_RATIO = 0.5       # boss DEF is half of your STR, up to BOSS_DEF
ENRAGE = 1.12        # boss attack grows 12% every turn
MIN_HIT = 0.02       # a hit never goes below 2% of your max HP
MAX_HIT = 0.15       # a hit never goes above 15% of your max HP (until turn 40)
LATE_TURN = 40
LATE_ENRAGE = 1.15   # after turn 40 everything grows faster so no fight lasts forever
COOLDOWN = 3 * 3600

BANNER_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'static', 'xboss.png')

# (minimum damage, Nexcoins, Nexite, Snowflakes)
TIERS = [
    (0, 8000, 25, 150),
    (1001, 15000, 50, 300),
    (5001, 30000, 90, 500),
    (10001, 50000, 140, 800),
    (25001, 80000, 200, 1200),
    (50001, 120000, 280, 1700),
    (100001, 180000, 360, 2300),
    (250001, 250000, 450, 3000),
    (500001, 330000, 550, 3800),
    (1000001, 420000, 650, 4800),
    (2000001, 520000, 750, 6000),
    (5000001, 650000, 850, 8000),
]


def banner_ok():
    return os.path.exists(BANNER_PATH) and os.path.getsize(BANNER_PATH) > 1000


def reward_for(damage):
    best = TIERS[0]
    for tier in TIERS:
        if damage >= tier[0]:
            best = tier
    return best


def next_tier(damage):
    for tier in TIERS:
        if damage < tier[0]:
            return tier
    return None


class BossStats(dict):
    def __init__(self):
        super().__init__(name=BOSS_NAME, hp=BOSS_HP, atk=BOSS_ATK, rarity='Celestial',
                         exp=(0, 0), coins=(0, 0), drop=None)
        self['def'] = BOSS_DEF
        self.view = None

    def __getitem__(self, key):
        if key == 'atk' and self.view is not None:
            return self.view.boss_attack_now()
        if key == 'def' and self.view is not None:
            return self.view.boss_defense_now()
        return super().__getitem__(key)


class XBossView(BattleView):
    def __init__(self, ctx, player_data, has_banner):
        self.total_damage = 0
        self._ehp = None
        self.finished = False
        self.has_banner = has_banner
        super().__init__(ctx, player_data, BossStats(), 0, 0)
        self.enemy.view = self

    @property
    def enemy_hp(self):
        return self._ehp

    @enemy_hp.setter
    def enemy_hp(self, value):
        old = self._ehp
        if old is not None and value < old:
            self.total_damage += old - value
        self._ehp = max(1, value)

    def boss_defense_now(self):
        return int(min(BOSS_DEF, max(BOSS_DEF_MIN, self.player_data['str'] * DEF_RATIO)))

    def boss_attack_now(self):
        max_hp = self.player_data['hp']
        pdef = self.player_data['def']
        late = LATE_ENRAGE ** max(0, self.turn - LATE_TURN)
        ramp = BOSS_ATK * (ENRAGE ** max(0, self.turn - 1))
        low = (MIN_HIT * max_hp + pdef / 2) * late
        high = (MAX_HIT * max_hp + pdef / 2) * late
        return int(max(low, min(ramp, high)))

    async def get_embed(self, result_text=""):
        embed = await super().get_embed(result_text)
        embed.title = f"{SF_ICON} {self.ctx.author.name} vs {BOSS_NAME}"
        embed.add_field(name="💥 Damage dealt", value=f"`{int(self.total_damage):,}`", inline=True)
        nxt = next_tier(self.total_damage)
        if nxt:
            embed.add_field(name="🎯 Next reward tier", value=f"`{nxt[0]:,}` damage", inline=True)
        else:
            embed.add_field(name="🎯 Reward tier", value="MAX", inline=True)
        if self.has_banner:
            embed.set_thumbnail(url='attachment://xboss.png')
        return embed

    def finish_fight(self, reason):
        if self.finished:
            return None
        self.finished = True
        damage = int(self.total_damage)
        _, nc, nx, sf = reward_for(damage)
        new_best = False
        found = players.search(Player.id == self.user_id)
        if found:
            p = found[0]
            wf = get_wf(p)
            wf['snowflakes'] += sf
            wf['earned'] += sf
            wf['xboss_total'] = int(wf.get('xboss_total', 0)) + damage
            wf['xboss_fights'] = int(wf.get('xboss_fights', 0)) + 1
            if damage > int(wf.get('xboss_best', 0)):
                wf['xboss_best'] = damage
                new_best = True
            wf['xboss_cd_until'] = time.time() + COOLDOWN
            players.update({
                'wf': wf,
                'nexcoins': p.get('nexcoins', 0) + nc,
                'nexite': p.get('nexite', 0) + nx,
            }, Player.id == self.user_id)
        embed = discord.Embed(title=f"{SF_ICON} X-BOSS FIGHT OVER", description=reason, color=ICE)
        embed.add_field(name="💥 Total damage", value=f"`{damage:,}`", inline=False)
        embed.add_field(name=f"{NC_ICON} Nexcoins", value=f"`+{nc:,}`", inline=True)
        embed.add_field(name=f"{NX_ICON} Nexite", value=f"`+{nx:,}`", inline=True)
        embed.add_field(name=f"{SF_ICON} Snowflakes", value=f"`+{sf:,}`", inline=True)
        if new_best:
            embed.add_field(name="🏆 New personal best!", value="Your highest damage so far.", inline=False)
        embed.set_footer(text=f"You can challenge the boss again in {COOLDOWN // 3600} hours")
        return embed

    async def end_battle(self, interaction, won):
        embed = self.finish_fight("The boss defeated you!")
        if embed:
            try:
                await interaction.followup.send(embed=embed)
            except Exception as e:
                print(f"xboss result error: {e}")
        self.stop()

    async def on_timeout(self):
        active_battles.discard(self.user_id)
        if self.finished:
            return
        embed = self.finish_fight("You stopped responding, so the fight ended.")
        if self.message and embed:
            try:
                await self.message.edit(embed=embed, view=None)
            except Exception:
                pass


class StartView(discord.ui.View):
    def __init__(self, ctx, has_banner):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.has_banner = has_banner
        self.message = None

    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("This isn't your fight!", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Fight!", emoji="⚔️", style=discord.ButtonStyle.red)
    async def fight(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = str(self.ctx.author.id)
        found = players.search(Player.id == uid)
        if not found:
            await interaction.response.send_message("Player not found.", ephemeral=True)
            return
        if uid in active_battles:
            await interaction.response.send_message("You're already in a battle!", ephemeral=True)
            return
        p = found[0]
        wf = get_wf(p)
        if time.time() < float(wf.get('xboss_cd_until', 0)):
            await interaction.response.send_message("The boss is still resting!", ephemeral=True)
            return
        active_battles.add(uid)
        try:
            view = XBossView(self.ctx, build_battle_player(p), self.has_banner)
            embed = await view.get_embed()
            await interaction.response.edit_message(embed=embed, view=view)
            view.message = interaction.message
        except Exception as e:
            active_battles.discard(uid)
            print(f"xboss start error: {e}")
            return
        self.stop()

    @discord.ui.button(label="Cancel", emoji="❌", style=discord.ButtonStyle.grey)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            embed=discord.Embed(description="Maybe next time.", color=ICE), view=None)
        self.stop()

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=None)
            except Exception:
                pass


class XBoss(commands.Cog, name="XBoss"):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="xboss")
    async def xboss(self, ctx):
        t = today()
        if t < EVENT_START or t > EVENT_END:
            await ctx.send(embed=discord.Embed(description="❄️ The Christmas boss isn't here right now.", color=ICE))
            return
        uid = str(ctx.author.id)
        found = players.search(Player.id == uid)
        if not found:
            await ctx.send(embed=discord.Embed(description="❌ You haven't started yet! Use `!start`", color=ICE))
            return
        if uid in active_battles:
            await ctx.send(embed=discord.Embed(description="❌ You're already in a battle! Finish it first.", color=ICE))
            return
        wf = get_wf(found[0])
        left = float(wf.get('xboss_cd_until', 0)) - time.time()
        if left > 0:
            h, rem = divmod(int(left), 3600)
            await ctx.send(embed=discord.Embed(
                description=f"⏳ The boss is resting! Challenge it again in **{h}h {rem // 60}m**.", color=ICE))
            return

        rows = []
        for i, (lo, nc, nx, sf) in enumerate(TIERS):
            if i + 1 < len(TIERS):
                rng = f"{lo:,}-{TIERS[i + 1][0] - 1:,}"
            else:
                rng = f"{lo:,}+"
            rows.append(f"`{rng}` → {NC_ICON} {nc:,} • {NX_ICON} {nx} • {SF_ICON} {sf:,}")
        desc = (
            "A frozen tyrant that can't be defeated. Fight until you fall. "
            "The more damage you deal, the bigger your reward!\n\n"
            f"<:hp:1530891103379652749> **HP:** `{BOSS_HP:,}` (never reaches zero)\n"
            f"<:def:1530891180173295738> **DEF:** `half of your STR, up to {BOSS_DEF:,}`\n"
            f"⚔️ **ATK:** `{int(MIN_HIT * 100)}%-{int(MAX_HIT * 100)}%` of your max HP per hit, rising every turn\n"
            f"⏳ **Cooldown:** {COOLDOWN // 3600} hours after the fight\n\n"
            "**🎁 Rewards by damage**\n" + "\n".join(rows)
        )
        embed = discord.Embed(title=f"{SF_ICON} {BOSS_NAME}", description=desc, color=ICE)
        embed.set_footer(text="Nexworld RPG • Winter Fest")
        has_banner = banner_ok()
        view = StartView(ctx, has_banner)
        if has_banner:
            embed.set_image(url='attachment://xboss.png')
            view.message = await ctx.send(embed=embed, view=view,
                                          file=discord.File(BANNER_PATH, filename='xboss.png'))
        else:
            view.message = await ctx.send(embed=embed, view=view)


async def setup(bot):
    await bot.add_cog(XBoss(bot))
