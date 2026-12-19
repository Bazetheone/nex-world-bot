import os
import random
import discord
from datetime import datetime, date, timezone, timedelta
from discord.ext import commands
from db import players, Player

ICE = 0x7FD4FF
NC_ICON = "<:nexcoin:1530890951437058128>"
SS_ICON = "<:starshard:1533458421037138020>"
NX_ICON = "<:nexite:1567658459342831636>"
SF_ICON = "❄️"

EVENT_NAME = "Winter Fest"
EVENT_START = date(2026, 12, 16)
GIFT_OPEN_DATE = date(2026, 12, 25)
GIFT_CLAIM_END = date(2026, 12, 31)
EVENT_END = date(2027, 1, 5)

GIFT_NEXCOINS = (25000, 50000)
GIFT_NEXITE = (10, 50)
GIFT_SNOWFLAKES = (500, 1000)
GIFT_STARSHARD_CHANCE = 0.05
GIFT_STARSHARDS = 10

BANNER_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'static', 'winterfest.png')

TEST_MODE = set()


def today():
    return datetime.now(timezone.utc).date()


def fmt(d):
    return f"{d.strftime('%b')} {d.day}"


def time_until_reset():
    now = datetime.now(timezone.utc)
    nxt = datetime(now.year, now.month, now.day, tzinfo=timezone.utc) + timedelta(days=1)
    secs = int((nxt - now).total_seconds())
    h, rem = divmod(secs, 3600)
    return f"{h}h {rem // 60}m"


def get_wf(p):
    wf = dict(p.get('wf') or {})
    wf['snowflakes'] = int(wf.get('snowflakes', 0))
    wf['earned'] = int(wf.get('earned', 0))
    wf['gifts'] = [dict(g) for g in wf.get('gifts', [])]
    wf.setdefault('last_claim', '')
    return wf


def is_admin_id(uid):
    try:
        from main import ADMIN_IDS
        return str(uid) in [str(a) for a in ADMIN_IDS]
    except Exception:
        return False


def open_allowed(uid):
    t = today()
    if t > EVENT_END:
        return False
    return t >= GIFT_OPEN_DATE or uid in TEST_MODE


def roll_gift():
    nc = random.randint(*GIFT_NEXCOINS)
    nx = random.randint(*GIFT_NEXITE)
    sf = random.randint(*GIFT_SNOWFLAKES)
    ss = GIFT_STARSHARDS if random.random() < GIFT_STARSHARD_CHANCE else 0
    return nc, nx, sf, ss


class WinterFest(commands.Cog, name="WinterFest"):
    def __init__(self, bot):
        self.bot = bot

    async def _player(self, ctx):
        found = players.search(Player.id == str(ctx.author.id))
        if not found:
            await ctx.send(embed=discord.Embed(
                description="❌ You haven't started yet! Use `!start`", color=ICE))
            return None
        return found[0]

    @commands.command(name="event")
    async def event_info(self, ctx):
        t = today()
        if t < EVENT_START:
            status = f"⏳ Starts {fmt(EVENT_START)}"
        elif t > EVENT_END:
            status = "🔒 This event has ended"
        else:
            status = f"🟢 Live now • {(EVENT_END - t).days + 1} day(s) left"
        desc = (
            f"{status}\n\n"
            f"Collect {SF_ICON} **Snowflakes**, open Christmas gifts and spend them in the event shop!\n\n"
            f"**📅 Schedule**\n"
            f"• Daily gifts: {fmt(EVENT_START)} to {fmt(GIFT_CLAIM_END)}\n"
            f"• Gifts can be opened from {fmt(GIFT_OPEN_DATE)}\n"
            f"• Event ends {fmt(EVENT_END)} (unopened gifts are lost!)\n\n"
            f"**📜 Commands**\n"
            f"`!winterdaily` / `!wd` — Claim your daily gift\n"
            f"`!gifts` — View your gifts\n"
            f"`!opengift <id>` / `!opengift all` — Open gifts\n"
            f"`!ebal` — Your Snowflakes\n"
            f"`!elb` — Event leaderboard\n"
            f"`!sf @user` — Throw a snowball, earn Snowflakes\n"
            f"`!eshop` — Event shop (spend your Snowflakes)\n"
            f"`!xboss` — Christmas Boss *(coming soon)*\n\n"
            f"**🎁 Each gift contains**\n"
            f"{NC_ICON} Nexcoins • {NX_ICON} Nexite • {SF_ICON} Snowflakes\n"
            f"{SS_ICON} plus a 5% chance of 10 Starshards"
        )
        embed = discord.Embed(title=f"{SF_ICON} {EVENT_NAME.upper()} {SF_ICON}", description=desc, color=ICE)
        embed.set_footer(text="Nexworld RPG • Dates use UTC")
        if os.path.exists(BANNER_PATH) and os.path.getsize(BANNER_PATH) > 1000:
            file = discord.File(BANNER_PATH, filename='winterfest.png')
            embed.set_image(url='attachment://winterfest.png')
            await ctx.send(embed=embed, file=file)
        else:
            await ctx.send(embed=embed)

    @commands.command(name="winterdaily", aliases=["wd"])
    async def winterdaily(self, ctx):
        p = await self._player(ctx)
        if not p:
            return
        t = today()
        if t < EVENT_START:
            await ctx.send(embed=discord.Embed(description=f"⏳ {EVENT_NAME} starts {fmt(EVENT_START)}!", color=ICE))
            return
        if t > EVENT_END:
            await ctx.send(embed=discord.Embed(description="🔒 The event has ended.", color=ICE))
            return
        if t > GIFT_CLAIM_END:
            await ctx.send(embed=discord.Embed(
                description=f"🔒 Daily gifts ended on {fmt(GIFT_CLAIM_END)}. You can still open the gifts you have with `!opengift all`.",
                color=ICE))
            return
        wf = get_wf(p)
        if wf['last_claim'] == t.isoformat():
            await ctx.send(embed=discord.Embed(
                description=f"⏳ You already claimed today's gift!\nNext gift in **{time_until_reset()}**.", color=ICE))
            return
        gid = max([g['id'] for g in wf['gifts']] + [0]) + 1
        wf['gifts'].append({'id': gid, 'claimed': t.isoformat(), 'opened': False})
        wf['last_claim'] = t.isoformat()
        players.update({'wf': wf}, Player.id == str(ctx.author.id))
        if t >= GIFT_OPEN_DATE:
            note = f"Open it now with `!opengift {gid}`."
        else:
            note = f"It unlocks on **{fmt(GIFT_OPEN_DATE)}**."
        embed = discord.Embed(
            title="🎁 Christmas Gift Claimed!",
            description=f"You got **Gift #{gid}**!\n{note}",
            color=ICE)
        embed.add_field(name="Gifts collected", value=f"`{len(wf['gifts'])}`", inline=True)
        embed.add_field(name="Next gift in", value=f"`{time_until_reset()}`", inline=True)
        await ctx.send(embed=embed)

    @commands.command(name="gifts")
    async def gifts(self, ctx):
        p = await self._player(ctx)
        if not p:
            return
        wf = get_wf(p)
        if not wf['gifts']:
            await ctx.send(embed=discord.Embed(
                description="🎁 You have no gifts yet. Claim one with `!wd`!", color=ICE))
            return
        t = today()
        unlocked = open_allowed(ctx.author.id)
        lines = []
        ready = 0
        for g in wf['gifts']:
            d = date.fromisoformat(g['claimed'])
            if g['opened']:
                status = "✅ Opened"
            elif t > EVENT_END:
                status = "❌ Expired"
            elif unlocked:
                status = "🎁 Ready to open"
                ready += 1
            else:
                status = f"🔒 Locked until {fmt(GIFT_OPEN_DATE)}"
            lines.append(f"`#{g['id']}` • claimed {fmt(d)} • {status}")
        embed = discord.Embed(title="🎁 YOUR CHRISTMAS GIFTS", description="\n".join(lines), color=ICE)
        embed.set_footer(text=f"Total gifts: {len(wf['gifts'])} • Ready to open: {ready}")
        await ctx.send(embed=embed)

    @commands.command(name="opengift", aliases=["og"])
    async def opengift(self, ctx, which: str = None):
        if not which:
            await ctx.send(embed=discord.Embed(
                description="Usage: `!opengift <id>` or `!opengift all`", color=ICE))
            return
        p = await self._player(ctx)
        if not p:
            return
        if today() > EVENT_END:
            await ctx.send(embed=discord.Embed(
                description="🔒 The event has ended. Unopened gifts are lost.", color=ICE))
            return
        if not open_allowed(ctx.author.id):
            await ctx.send(embed=discord.Embed(
                description=f"🔒 Gifts unlock on **{fmt(GIFT_OPEN_DATE)}**!", color=ICE))
            return
        wf = get_wf(p)
        if which.lower() == 'all':
            targets = [g for g in wf['gifts'] if not g['opened']]
        else:
            try:
                gid = int(which.strip('#(). '))
            except ValueError:
                await ctx.send(embed=discord.Embed(
                    description="Usage: `!opengift <id>` or `!opengift all`", color=ICE))
                return
            g = next((x for x in wf['gifts'] if x['id'] == gid), None)
            if not g:
                await ctx.send(embed=discord.Embed(description=f"❌ Gift `#{gid}` not found!", color=ICE))
                return
            if g['opened']:
                await ctx.send(embed=discord.Embed(description=f"✅ Gift `#{gid}` is already opened!", color=ICE))
                return
            targets = [g]
        if not targets:
            await ctx.send(embed=discord.Embed(description="🎁 You have no unopened gifts.", color=ICE))
            return
        total = {'nc': 0, 'nx': 0, 'sf': 0, 'ss': 0}
        for g in targets:
            nc, nx, sf, ss = roll_gift()
            g['opened'] = True
            g['rewards'] = {'nc': nc, 'nx': nx, 'sf': sf, 'ss': ss}
            total['nc'] += nc
            total['nx'] += nx
            total['sf'] += sf
            total['ss'] += ss
        wf['snowflakes'] += total['sf']
        wf['earned'] += total['sf']
        players.update({
            'wf': wf,
            'nexcoins': p.get('nexcoins', 0) + total['nc'],
            'nexite': p.get('nexite', 0) + total['nx'],
            'starshards': p.get('starshards', 0) + total['ss'],
        }, Player.id == str(ctx.author.id))
        if len(targets) == 1:
            title = f"🎁 Gift #{targets[0]['id']} Opened!"
        else:
            title = f"🎁 {len(targets)} Gifts Opened!"
        embed = discord.Embed(title=title, color=ICE)
        embed.add_field(name=f"{NC_ICON} Nexcoins", value=f"`+{total['nc']:,}`", inline=True)
        embed.add_field(name=f"{NX_ICON} Nexite", value=f"`+{total['nx']:,}`", inline=True)
        embed.add_field(name=f"{SF_ICON} Snowflakes", value=f"`+{total['sf']:,}`", inline=True)
        if total['ss']:
            embed.add_field(name=f"{SS_ICON} Starshards", value=f"`+{total['ss']}` 🎉 Lucky!", inline=True)
        embed.set_footer(text=f"Snowflake balance: {wf['snowflakes']:,}")
        await ctx.send(embed=embed)

    @commands.command(name="ebal", aliases=["eventbalance"])
    async def ebal(self, ctx):
        p = await self._player(ctx)
        if not p:
            return
        wf = get_wf(p)
        embed = discord.Embed(title=f"{SF_ICON} {ctx.author.display_name}'s Snowflakes", color=ICE)
        embed.add_field(name="Balance", value=f"{SF_ICON} `{wf['snowflakes']:,}`", inline=True)
        embed.add_field(name="Total earned", value=f"`{wf['earned']:,}`", inline=True)
        embed.add_field(name="Gifts", value=f"`{len(wf['gifts'])}`", inline=True)
        await ctx.send(embed=embed)

    @commands.command(name="elb", aliases=["eventleaderboard"])
    async def elb(self, ctx):
        rows = []
        for p in players.all():
            wf = p.get('wf') or {}
            earned = int(wf.get('earned', 0))
            if earned > 0:
                rows.append((earned, p.get('id')))
        rows.sort(reverse=True)
        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for i, (earned, uid) in enumerate(rows[:10]):
            mark = medals[i] if i < 3 else f"`{i + 1}.`"
            lines.append(f"{mark} <@{uid}> — {SF_ICON} `{earned:,}`")
        embed = discord.Embed(
            title=f"{SF_ICON} {EVENT_NAME} Leaderboard",
            description="\n".join(lines) or "No one has earned Snowflakes yet!",
            color=ICE)
        embed.set_footer(text="Ranked by total Snowflakes earned")
        await ctx.send(embed=embed)

    @commands.command(name="eventtest")
    async def eventtest(self, ctx):
        if not is_admin_id(ctx.author.id):
            await ctx.send("❌ Admins only.")
            return
        uid = ctx.author.id
        if uid in TEST_MODE:
            TEST_MODE.discard(uid)
            await ctx.send("🔒 Early gift opening is OFF for you.")
        else:
            TEST_MODE.add(uid)
            await ctx.send("🔓 Early gift opening is ON for you only (resets when the bot restarts).")

    @commands.command(name="givesnowflakes")
    async def givesnowflakes(self, ctx, member: discord.Member = None, amount: int = None):
        if not is_admin_id(ctx.author.id):
            await ctx.send("❌ Admins only.")
            return
        if member is None or amount is None or amount == 0:
            await ctx.send("Usage: `!givesnowflakes @user <amount>` (use a minus to take away)")
            return
        found = players.search(Player.id == str(member.id))
        if not found:
            await ctx.send("❌ Player not found.")
            return
        wf = get_wf(found[0])
        wf['snowflakes'] = max(0, wf['snowflakes'] + amount)
        if amount > 0:
            wf['earned'] += amount
        players.update({'wf': wf}, Player.id == str(member.id))
        await ctx.send(embed=discord.Embed(
            description=f"{SF_ICON} {member.mention} now has `{wf['snowflakes']:,}` Snowflakes.", color=ICE))


async def setup(bot):
    await bot.add_cog(WinterFest(bot))
