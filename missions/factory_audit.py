"""Compatibility exports and budget report for South Bay factory scenarios."""
from missions.simulation.factories import (
    times, SINGLE, PAIRS, TRIPLES, FRAMES, Pressure, FactoryLoss, Impact, factories, missing,
    service, recurring_load, _finish_with_loss, production_queue, loss_impact, pressure, gap,
    shift_starts, role_waits, report_pressure,
)
from missions.simulation.economy import (
    COST, budget,
)


def report_budget(m, cls, until=4300):
    from .simulation.orders import read_orders
    from .validators.common import sections

    sec = sections(m)
    # branch2: first four TTNK on the field by frame 3736, order at 900.
    # Keep the published budget scenario reproducible, including its initial delay.
    samples = dict(SINGLE,TTNK=709)
    for lab in (None,600):
        orders = list(read_orders(m,cls,lab))
        groups = factories(orders)
        for c in cls.enemy_countries:
            cash = int(sec(c+' House')['Credits'])*100
            local = [o for o in orders if o.owner==c]
            total,first = budget(local,until,cash)
            print(c,'实验室',lab,'名义订单',total,'合计',sum(total.values()),'首次超预算',first)
            if lab is None or c not in groups:
                continue
            for dual in (False,True):
                p = pressure(groups[c],until,dual,single=samples)
                print('  ', '同型成对' if dual else '单厂串行','重工请求',p.requests,
                      '需求帧',p.busy,'最长排队',p.worst,'期末剩余',p.tail)
