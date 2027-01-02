"""South Bay assault and counter-raid assembly on the approaches to the gate."""
from dataclasses import replace

from missions.levels.bay_lakes import RichSectorLakes


def rally_plan(base):
    # The lab delay moves with the slot. Otherwise a late lab can catch an earlier slot.
    lead = 58
    shift = base.air_pair.lead-lead
    stops = {'West siege':90,'East siege':91}
    orders = []
    for order in base.assaults:
        if order.name in stops:
            order = replace(order,via=(stops[order.name],),gather_before_attack=False)
        elif order.name==base.air_pair.air:
            order = replace(order,first=order.first+shift)
        orders.append(order)
    return replace(base,assaults=tuple(orders),air_pair=replace(base.air_pair,lead=lead))


class RichSectorRally(RichSectorLakes):
    variant = 'rich-sector-rally'
    title = '南湾防线 · 前沿集合'
    header = RichSectorLakes.header.replace(RichSectorLakes.variant,variant)
    # UV coordinates. Keep the four teams off the shared scout and gate waypoints.
    points = {**RichSectorLakes.points,90:(77,111),91:(88,111),92:(85,109),93:(73,110)}
    # The alarm is on the opposite shore from the factory that responds.
    flank_assembly = {14:92,15:93}
    production = rally_plan(RichSectorLakes.production)


class RichSectorWatch(RichSectorRally):
    """Protect the western batteries while the breach orders are still in production."""
    variant = 'rich-sector-watch'
    title = '南湾防线 · 西岸接防'
    header = RichSectorRally.header.replace(RichSectorRally.variant,variant)
    # The first standing patrol still covers the factories. The second makes a
    # long sweep and can be lost before the alarm. Keep a short independent
    # circuit inside the batteries, with a separate stop for the first relief.
    patrol_points = {**RichSectorRally.patrol_points,57:(45,93),58:(44.5,97.5),89:(42,92)}
    watch_posts = (57,58,89)
    fixed_watch = frozenset({(47,99),(50,95)})

    @classmethod
    def infill_sites(cls):
        for owner,name,u,v,task in super().infill_sites():
            if name=='HTNK' and (u,v) in cls.fixed_watch:
                task = 'Guard'
            yield owner,name,u,v,task
