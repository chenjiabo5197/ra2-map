"""Compute factory routes and align the opening ground and air requests."""
from dataclasses import replace
from heapq import heappop, heappush
from math import dist, inf, lcm, sqrt
from ra2map.placement import factory_exit
from missions.validators.common import inspect_layout, sections
from missions.validators.factories import production_site


def land_distances(land, goal):
    """Geometric distances to a shared landmark. No corner cuts or terrain speeds."""
    if goal not in land:
        return {}
    best = {goal: 0.0}
    queue = [(0.0, goal)]
    steps = [(dx, dy, sqrt(2) if dx and dy else 1)
             for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]
    while queue:
        cost, (x, y) = heappop(queue)
        if cost > best[x, y]:
            continue
        for dx, dy, length in steps:
            pos = x+dx, y+dy
            if pos not in land or cost+length >= best.get(pos, inf):
                continue
            if dx and dy and ((x+dx, y) not in land or (x, y+dy) not in land):
                continue
            best[pos] = cost+length
            heappush(queue, (best[pos], pos))
    return best


def factory_routes(m, cls, attacks, waypoint=6):
    """Compare possible factories by owner. A team is not tied to one factory."""
    if waypoint not in m.wp:
        raise ValueError(f'缺少比较路点 {waypoint}')
    layout = inspect_layout(m, sections(m), cls)
    goal = m.wp[waypoint]
    free = land_distances(layout.land, goal)
    occupied = land_distances(layout.land-layout.occupied, goal)
    ground, air = set(), set()
    for order in attacks:
        for row in order.force:
            unit = row.split(',')[1]
            if production_site(unit) == 'NAWEAP':
                (air if unit == 'ZEP' else ground).add(order.owner)
    for kind, house, name, (x, y), _ in m.objects:
        owner = house.removesuffix(' House')
        if kind != 'Structures' or name != 'NAWEAP' or owner not in ground | air:
            continue
        # The vehicle at (+4,+1) in dual6 is still on the last foundation
        # column. Start the walk on the first free tile outside that edge.
        exit_cell = factory_exit(x,y)
        yield (owner, layout.coords[x+1, y+1],
               free.get(exit_cell, inf) if owner in ground else None,
               occupied.get(exit_cell, inf) if owner in ground else None,
               dist((x+2, y), goal) if owner in air else None)


def paired_air(air, armor, lead):
    """One hypothetical cycle, anchored to armor without advancing the air unlock."""
    if (air.first is None or armor.first is None or not air.period or not armor.period
            or air.period < armor.period):
        return ()
    cycle = lcm(armor.period, air.period)
    first = armor.first-lead
    if first < air.first:
        first += (air.first-first+armor.period-1)//armor.period * armor.period
    # Snap each ideal interval to the preceding armor slot. The cycle retains
    # exactly the original number of requests, including the wraparound interval.
    return tuple(replace(air, first=first + t//armor.period * armor.period, period=cycle)
                 for t in range(0, cycle, air.period))
