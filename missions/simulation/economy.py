"""Price orders at their actual scheduled ticks, independent of queue delays."""
from .orders import times


# Scenario prices. See docs/snow-echo.md for sample provenance and omissions.
COST = {'E2':100,'DOG':200,'FLAKT':300,'SHK':500,'HTNK':900,'HTK':500,'TTNK':1200,
        'APOC':1750,'V3':800,'ZEP':2000,'NANRCT':1000,'NAWEAP':2000,
        'NAPOWR':600,'GAPOWR':800}


def budget(orders, until, credits):
    """Price requested slots, not actual purchases, in trigger time order."""
    due = []
    for o in orders:
        if o.first is None or o.first>until:
            continue
        price = sum(int(n)*COST[unit] for n,unit in (row.split(',') for row in o.force))
        due.extend((t,o.role,price) for t in times(o,until))
    first = None
    totals = {}
    for t,role,price in sorted(due):
        totals[role] = totals.get(role,0)+price
        credits -= price
        if credits<0 and first is None:
            first = t
    return totals,first
