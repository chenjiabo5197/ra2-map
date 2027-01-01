"""Optional factory air clock. Ground orders keep their opening and repeat timers."""
from dataclasses import dataclass
from math import lcm


@dataclass(frozen=True)
class AirPair:
    air: str
    armor: str
    lead: int

    def resolve(self, orders):
        table = {o.name:o for o in orders}
        if self.air not in table or self.armor not in table:
            raise ValueError('missing air or armor order')
        air, ground = table[self.air], table[self.armor]
        for o, unit in ((air, 'ZEP'), (ground, 'HTNK')):
            if (len(o.force)!=1 or o.force[0][1]!=unit or not o.period or o.period<=0
                    or o.first<0 or o.via or o.attack_waypoints or o.load_at_rally
                    or o.needs_war_factory or o.start_after_allied_yard_loss or o.stop_on_allied_yard_loss
                    or o.after_arrival_of is not None or o.after_timeout_of is not None
                    or o.handoff_on_breach is not None):
                raise ValueError('air pairing needs plain periodic air and armor orders')
        if (not air.needs_lab or ground.needs_lab or ground.target!=1 or air.period<ground.period
                or type(self.lead) is not int or not 0<=self.lead<ground.period):
            raise ValueError('invalid air pairing, lab gate or lead')
        cycle = lcm(air.period, ground.period)
        offsets = tuple(t//ground.period*ground.period for t in range(0,cycle,air.period))
        first = ground.first-self.lead
        first += max(0, (air.first-first+ground.period-1)//ground.period)*ground.period
        return AirClock(air.name, air.first, first, ground.period, cycle, offsets)


@dataclass(frozen=True)
class AirClock:
    name: str
    warmup: int
    first: int
    step: int
    cycle: int
    offsets: tuple[int, ...]

    @property
    def extra_count(self):
        # The normal order allocation supplies the first request and its loop.
        return 4+2*(len(self.offsets)-1)

    def starts(self, lab_at):
        earliest = lab_at + self.warmup
        slot = self.first + max(0, (earliest-self.first+self.step-1)//self.step)*self.step
        return tuple(slot+delay for delay in self.offsets)

    def register(self, mission, pair, owner, build, act):
        starter, loop = pair
        ready = len(mission.variables)
        pulse = ready+1
        mission.variables.extend(('AirReady,0','ArmorSlot,0'))
        base = mission.ids.claim_block(self.extra_count, self.name+' clocks', 52)
        warm, start, clock, discard = range(base,base+4)
        trigger = mission.trigger

        def enable(n):
            return act(53,f'0100{n:04d}',2)

        # Do not put the lab condition on the repeating ground clock. Setting
        # the lab flag would move its origin to the time the lab appeared.
        trigger(warm,self.name+' ready',[(13,self.warmup),(36,mission.lab_flag)],
                [act(56,ready)],owner=owner)
        trigger(start,self.name+' slot',[(13,self.first)],[act(56,pulse),enable(clock)],owner=owner)
        trigger(clock,self.name+' slot repeat',[(13,self.step)],[act(56,pulse)],owner=owner,
                repeat=True,disabled=True)
        # Clear Local (57) is an explicit experimental assumption. A slot
        # before readiness must not survive until the player builds the lab.
        trigger(discard,self.name+' discard',[(36,pulse),(37,ready)],[act(57,pulse)],
                owner=owner,repeat=True)
        launch = [build,enable(loop)]
        for i,delta in enumerate(self.offsets[1:],1):
            other = base+4+2*(i-1)
            launch.append(enable(other))
            label = f'{self.name} phase {i+1}'
            trigger(other,label,[(13,delta)],[build,enable(other+1)],owner=owner,disabled=True)
            trigger(other+1,label+' repeat',[(13,self.cycle)],[build],owner=owner,
                    repeat=True,disabled=True)
        trigger(starter,self.name,[(36,pulse),(36,ready)],launch,owner=owner)
        trigger(loop,self.name+' repeat',[(13,self.cycle)],[build],owner=owner,
                repeat=True,disabled=True)
