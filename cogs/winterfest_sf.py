import random
import time
import discord
from discord.ext import commands
from db import players, Player
from cogs.winterfest import today, get_wf, ICE, SF_ICON, EVENT_NAME, EVENT_START, EVENT_END

SF_THROWS_PER_SESSION = 3
SF_COOLDOWN = 300           # seconds after the last throw of a session
SF_SESSION_WINDOW = 600     # a half-finished session resets after this long
SF_SAME_TARGET_LOCK = 3600  # same player can be hit once per hour
SF_REWARD = (8, 12)


def _msg(text):
    return discord.Embed(description=text, color=ICE)


class SnowballFight(commands.Cog, name="SnowballFight"):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="snowballfight", aliases=["sf"])
    async def snowballfight(self, ctx, target: discord.Member = None):
        t = today()
        if t < EVENT_START or t > EVENT_END:
            await ctx.send(embed=_msg(f"❄️ {EVENT_NAME} isn't running right now."))
            return
        if target is None:
            await ctx.send(embed=_msg("Usage: `!sf @user`\nThrow a snowball at another player to earn Snowflakes!"))
            return
        if target.bot or target.id == ctx.author.id:
            await ctx.send(embed=_msg("❌ You can't throw a snowball at that target!"))
            return
        me = players.search(Player.id == str(ctx.author.id))
        if not me:
            await ctx.send(embed=_msg("❌ You haven't started yet! Use `!start`"))
            return
        them = players.search(Player.id == str(target.id))
        if not them:
            await ctx.send(embed=_msg(f"❌ **{target.display_name}** hasn't started Nexworld yet!"))
            return

        wf = get_wf(me[0])
        now = time.time()

        cd_until = float(wf.get('sf_cd_until', 0))
        if now < cd_until:
            m, s = divmod(int(cd_until - now), 60)
            await ctx.send(embed=_msg(f"⏳ Your arm needs a rest! Next snowball in **{m}m {s}s**."))
            return

        targets = [str(x) for x in wf.get('sf_targets', [])]
        last = float(wf.get('sf_last', 0))
        if len(targets) >= SF_THROWS_PER_SESSION or (targets and now - last > SF_SESSION_WINDOW):
            targets = []
        hits = {str(k): float(v) for k, v in dict(wf.get('sf_hits', {})).items()
                if now - float(v) < SF_SAME_TARGET_LOCK}

        tid = str(target.id)
        if tid in hits or tid in targets:
            if tid in hits:
                mins = int((SF_SAME_TARGET_LOCK - (now - hits[tid])) // 60) + 1
                text = f"❌ You already hit **{target.display_name}** recently! Try again in about {mins} min."
            else:
                text = "❌ You already hit that player this session!"
            await ctx.send(embed=_msg(text))
            return

        gain = random.randint(*SF_REWARD)
        targets.append(tid)
        hits[tid] = now
        wf['sf_targets'] = targets
        wf['sf_hits'] = hits
        wf['sf_last'] = now
        wf['sf_count'] = int(wf.get('sf_count', 0)) + 1
        wf['snowflakes'] += gain
        wf['earned'] += gain
        left = SF_THROWS_PER_SESSION - len(targets)
        if left <= 0:
            wf['sf_cd_until'] = now + SF_COOLDOWN
        players.update({'wf': wf}, Player.id == str(ctx.author.id))

        embed = discord.Embed(
            title=f"{SF_ICON} SNOWBALL FIGHT!",
            description=f"**{ctx.author.display_name}** threw a snowball at **{target.display_name}**!",
            color=ICE)
        embed.add_field(name="Snowflakes earned", value=f"{SF_ICON} `+{gain}`", inline=True)
        embed.add_field(name="Result", value="✅ Successful hit", inline=True)
        if left > 0:
            embed.set_footer(text=f"Throws left this session: {left}")
        else:
            embed.set_footer(text=f"Session complete! Cooldown: {SF_COOLDOWN // 60} minutes")
        await ctx.send(content=target.mention, embed=embed)


async def setup(bot):
    await bot.add_cog(SnowballFight(bot))
