"""South Bay factory assaults. Keep the two opening branches and all defense orders."""
from dataclasses import replace

from missions.levels.bay_fleet import RichSectorCover


def coordinated_push(base):
    """Apply the attack changes to a sector production plan, including later defense revisions."""
    orders = []
    for order in base.assaults:
        if order.name in ('West siege','East siege'):
            order = replace(order,gather_before_attack=True)
        elif order.name=='North tesla':
            # The northern factories dispatched triplets. In 192157 every third
            # four-tank order had to wait for the next order's first batch.
            order = replace(order,force=((3,'TTNK'),))
        orders.append(order)

    # 3 x 4 -> 4 x 3 per 2160 ticks. After the second heavy order leave time
    # for both APOC batches (2 x 709 frames). Keep the scout clocks separate.
    tesla = next(o for o in orders if o.name=='North tesla')
    heavy = next(o for o in orders if o.name=='North heavy')
    orders.append(replace(tesla,name='North tesla support',limit=1,
                          first=heavy.first+heavy.period+96,period=3*tesla.period))
    # Move the lab gate and the slots together. Moving only the slots lets a
    # newly built lab catch the preceding slot and launch 285 ticks EARLIER.
    shift = 75
    pair = base.air_pair
    orders = tuple(replace(o,first=o.first+shift) if o.name==pair.air else o for o in orders)
    return replace(base,assaults=orders,air_pair=replace(pair,lead=pair.lead-shift))


class RichSectorPush(RichSectorCover):
    variant = 'rich-sector-push'
    title = '区域防守版 · 协同攻坚'
    header = RichSectorCover.header.replace(RichSectorCover.variant,variant)
    production = coordinated_push(RichSectorCover.production)
