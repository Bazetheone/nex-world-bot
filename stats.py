# Stat system helpers: percentage gear, Magic Power, effective stats.
# Nothing here writes to the database.

STAT_KEYS = ('hp', 'str', 'def', 'mag')

# Race bonuses: multipliers on final HP / STR / DEF, 'mp' = extra Magic Power points
RACE_BONUS = {
    'Dragon-kin': {'hp': 1.15, 'str': 1.25, 'def': 1.20},
    'Seraphim': {'hp': 1.20, 'str': 1.10, 'def': 1.15, 'mp': 10},
}
MAIN_THRESHOLD = 0.8
UPGRADE_STEP = 0.3
MP_DAMAGE_BONUS = 0.15   # extra damage at 100% Magic Power
MP_HEAL_BONUS = 0.6      # extra healing at 100% Magic Power
MP_SHIELD_BONUS = 0.6    # extra shield at 100% Magic Power
MP_GEAR_WEIGHT = 0.5     # gear MAG counts this much toward Magic Power
HEAL_CAP = 0.65          # one heal never restores more than this share of max HP
SHIELD_CAP = 0.5         # one shield never exceeds this share of max HP

# rarity: (main stat %, other stat %)
GEAR_PCT = {
    'Common': (2.0, 1.0), 'Uncommon': (4.0, 2.0), 'Rare': (6.0, 3.0),
    'Epic': (10.0, 5.0), 'Legendary': (15.0, 7.5), 'Mythic': (22.0, 11.0),
    'Mythical': (22.0, 11.0), 'Godly': (26.0, 13.0), 'Divine': (28.0, 14.0),
    'Celestial': (30.0, 15.0),
}

# rarity: main stat % (other stats get half)
PET_PCT = {
    'Common': 3.0, 'Uncommon': 4.0, 'Rare': 6.0, 'Epic': 9.0,
    'Legendary': 12.0, 'Mythic': 16.0, 'Mythical': 16.0, 'Godly': 19.0,
    'Divine': 22.0, 'Celestial': 25.0,
}


def derive_item_pct(item, is_pet=False):
    existing = item.get('pct')
    if existing:
        return {k: float(v) for k, v in existing.items() if k in STAT_KEYS}
    stats = {k: v for k, v in (item.get('stats') or {}).items() if k in STAT_KEYS and v}
    if not stats:
        return {}
    rarity = item.get('rarity', 'Common')
    if is_pet or item.get('type') == 'pet':
        main = PET_PCT.get(rarity, PET_PCT['Common'])
        other = main / 2
    else:
        main, other = GEAR_PCT.get(rarity, GEAR_PCT['Common'])
    top = max(stats.values())
    return {k: (main if v >= top * MAIN_THRESHOLD else other) for k, v in stats.items()}


def _affinity(item_name, race):
    try:
        from cogs.shop import get_affinity_multiplier
        return get_affinity_multiplier(item_name, race)
    except Exception:
        return 1.0


def get_gear_bonuses(p):
    bonus = {k: 0.0 for k in STAT_KEYS}
    race = p.get('race')
    for slot, item in (p.get('equipped') or {}).items():
        if not item or not isinstance(item, dict):
            continue
        pct = derive_item_pct(item, is_pet=(slot == 'pet'))
        mult = _affinity(item.get('name', ''), race)
        up = 1 + UPGRADE_STEP * (item.get('upgrade_level', 1) - 1)
        for stat, val in pct.items():
            bonus[stat] += val * mult * up
    return bonus


def old_flat_bonus(p):
    total = {k: 0 for k in STAT_KEYS}
    for slot, item in (p.get('equipped') or {}).items():
        if item and isinstance(item, dict) and not item.get('pct_mode'):
            for stat, val in (item.get('stats') or {}).items():
                if stat in total:
                    total[stat] += val
    return total


def base_stats(p):
    base = {k: p.get(k, 0) for k in STAT_KEYS}
    flat = old_flat_bonus(p)
    for k in STAT_KEYS:
        base[k] = max(1, base[k] - flat[k])
    return base


def get_effective_stats(p):
    base = base_stats(p)
    bonus = get_gear_bonuses(p)
    rb = RACE_BONUS.get(p.get('race'), {})
    eff = {k: int(base[k] * (1 + bonus[k] / 100) * rb.get(k, 1.0)) for k in ('hp', 'str', 'def')}
    mp_pct = min(100.0, base['mag'] / 100 + bonus['mag'] * MP_GEAR_WEIGHT + rb.get('mp', 0))
    eff['magic_power_pct'] = mp_pct
    eff['magic_power'] = mp_pct / 100
    return eff, base, bonus


def magic_bar(pct, length=10):
    filled = int(round(pct / 100 * length))
    filled = max(0, min(length, filled))
    return "▰" * filled + "▱" * (length - filled) + f" {pct:.1f}%"


def build_battle_player(p):
    try:
        if not p or 'race' not in p or 'hp' not in p:
            return p
        eff, base, bonus = get_effective_stats(p)
        mp = eff['magic_power']
        q = dict(p)
        q['hp'] = eff['hp']
        q['def'] = eff['def']
        q['str'] = int(eff['str'] * (1 + MP_DAMAGE_BONUS * mp))
        q['mag'] = 0
        q['magic_power'] = mp
        return q
    except Exception:
        return p


def scale_effect(effect, mp):
    if not effect or not mp:
        return effect
    e = dict(effect)
    t = e.get('type')
    if 'heal_pct' in e:
        e['heal_pct'] = min(HEAL_CAP, e['heal_pct'] * (1 + MP_HEAL_BONUS * mp))
    if t == 'shield' and 'shield_pct' in e:
        e['shield_pct'] = min(SHIELD_CAP, e['shield_pct'] * (1 + MP_SHIELD_BONUS * mp))
    if t == 'buff_self' and 'pct' in e:
        e['pct'] = e['pct'] + max(0.0, 0.5 - e['pct']) * mp
    return e

# 4x EXP every Saturday and Sunday (UTC)
WEEKEND_EXP_MULT = 4.0


def weekend_exp_multiplier():
    from datetime import datetime, timezone
    return WEEKEND_EXP_MULT if datetime.now(timezone.utc).weekday() >= 5 else 1.0
