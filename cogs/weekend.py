import discord
from datetime import datetime, timezone, timedelta
from discord.ext import commands

try:
    from stats import WEEKEND_EXP_MULT
except Exception:
    WEEKEND_EXP_MULT = 4.0

GOLD = 0xFFD700


def weekend_status():
    now = datetime.now(timezone.utc)
    midnight = datetime(now.year, now.month, now.day, tzinfo=timezone.utc)
    wd = now.weekday()
    if wd >= 5:
        return True, midnight + timedelta(days=7 - wd)
    return False, midnight + timedelta(days=5 - wd)


class Weekend(commands.Cog, name="Weekend"):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="weekend", aliases=["4x"])
    async def weekend(self, ctx):
        active, target = weekend_status()
        ts = int(target.timestamp())
        mult = f"{WEEKEND_EXP_MULT:g}x"
        if active:
            embed = discord.Embed(
                title=f"⚡ {mult} EXP WEEKEND IS LIVE!",
                description=(f"Every **battle**, **exploration** and **raid** gives **{mult} EXP** right now!\n\n"
                             f"Ends <t:{ts}:R>\n<t:{ts}:F>"),
                color=GOLD)
        else:
            embed = discord.Embed(
                title=f"⚡ {mult} EXP WEEKENDS",
                description=(f"Every **Saturday and Sunday** gives **{mult} EXP** from battles, exploration and raids.\n\n"
                             f"Next one starts <t:{ts}:R>\n<t:{ts}:F>"),
                color=GOLD)
        embed.set_footer(text="Times show in your own timezone • Nexworld RPG")
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Weekend(bot))
