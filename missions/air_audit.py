"""Replay only the exported air-clock triggers, without production or movement."""
from dataclasses import replace
from heapq import heappop, heappush

from missions.mechanics.coordination import AirPair
from missions.validators.common import require, sections, trigger_tables


def sync_trial(cls, lead):
    """Use the earliest regular frontal tank order as the timing reference."""
    orders = cls.production.assaults
    air = [o for o in orders if o.force[0][1]=='ZEP' and o.needs_lab]
    armor = [o for o in orders if len(o.force)==1 and o.force[0][1]=='HTNK' and o.target==1 and o.period]
    require(len(air)==1 and armor, '需要一支科技空袭队和定时正面犀牛队')
    pair = AirPair(air[0].name, min(armor,key=lambda o:o.first).name, lead)

    class Coordinated(cls):
        production = replace(cls.production,air_pair=pair)

    return Coordinated


class AirReplay:
    """A timer/flag model. Each timer starts at activation, or at lab acquisition."""
    def __init__(self, m, name):
        sec = sections(m)
        triggers, _, events, actions, _, modes = trigger_tables(sec)
        self.lab = next(k for k,v in sec('VariableNames').items() if v=='AlliedLabSeen,0')
        self.keys = [k for k,v in triggers.items()
                     if v.split(',')[2]==name or v.split(',')[2].startswith(name+' ')]
        self.initial = [k for k in self.keys if triggers[k].split(',')[3]=='0']
        self.actions = actions
        self.repeat = {k for k in self.keys if modes[k]=='2'}
        self.timers = {k:int(events[k][0][2]) for k in self.keys if events[k][0][0]=='13'}
        self.gates = {k:events[k] for k in self.keys if k not in self.timers}
        self.warm = next(k for k in self.keys if ('36','0',self.lab) in events[k])

    def run(self, lab_at, until, *, clear=True, ready_first=True):
        due, issued = [], []
        active, done = set(), set()

        def schedule(k, now):
            priority = 0 if (k==self.warm)==ready_first else 1
            heappush(due, (now+self.timers[k],priority,k))

        def fire(k, now):
            for op,_,arg,*_ in self.actions[k]:
                if op=='56':
                    active.add(arg)
                elif op=='57':
                    if clear:
                        active.discard(arg)
                elif op=='53':
                    schedule(arg, now)
                elif op=='4':
                    issued.append(now)
                else:
                    raise ValueError(f'未知空袭动作 {op}')
            if k not in self.repeat:
                done.add(k)
            elif k in self.timers:
                schedule(k,now)

        for k in self.initial:
            if k==self.warm:
                if lab_at is not None:
                    schedule(k,lab_at)
            elif k in self.timers:
                schedule(k,0)
        while due and due[0][0]<=until:
            now,_,k = heappop(due)
            fire(k,now)
            for gate,conditions in self.gates.items():
                if gate not in done and all((v in active)==(op=='36') for op,_,v in conditions):
                    fire(gate,now)
        return issued


def check_air_timing(m, production):
    """Cross-check the exported graph against the two original production clocks."""
    clock = production.air_clock
    replay = AirReplay(m,clock.name)
    require(not replay.run(None,clock.first+3*clock.cycle), '未建实验室却出现空袭')
    # Include a full set of residues after earlier slots have been discarded.
    late = clock.first + 2*clock.step - clock.warmup
    for lab_at in (0,*range(late,late+clock.step)):
        starts = clock.starts(lab_at)
        until = starts[0]+2*clock.cycle-1
        expected = [s+delta for delta in (0,clock.cycle) for s in starts]
        require(replay.run(lab_at,until)==expected, f'空袭排期不符，实验室计时 {lab_at}')
    # A simultaneous pulse can be discarded before the warmup trigger runs.
    delayed = replay.run(late,late+clock.warmup+clock.step,ready_first=False)
    require(delayed==[late+clock.warmup+clock.step], '同刻先后顺序导致漏单或重复请求')
    return replay
