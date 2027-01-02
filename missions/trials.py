"""One fixed proving ground. Only test equipment and orders vary."""

from random import Random

from ra2map.render_minimap import center
from ra2map.terrain import box, near, uv, xy, wood_bridge
from missions.core import Campaign
from missions.settings import RED
from missions.experiments.common import (
    PADS, AI, WELL, FIELD_POINTS, ORANGE, GOALS, REACTOR, BRIDGE_GUARD,
)
from missions.experiments.air import LAB_SITE
from missions.experiments import CASES


class ProvingGround(Campaign):
    number, variant = 1, 'lab'
    width, height, local = 64,56,(5,6,54,44)
    credits = 160
    deck = wood_bridge((46,67),(57,67))
    seed = 731
    case = 'base'
    trial_end = None
    skip_min_defense = False
    equipment = ()
    field_sites = ()  # Additional Soviet structures on existing ground. Do not repave.
    partner_sites = partner_miners = ()
    bridge_guards = naval_guards = ()
    naval_island = {}
    target_yard_strength = None
    target_conyard_strength = None
    close_enough = None
    points = FIELD_POINTS
    goals = GOALS
    defenses = (('NACNST',*points[6]),)
    neutral = (('CAOILD',*WELL),)
    base = (('GACNST',11,43),('GAPOWR',10,38),('GAREFN',18,43),
            ('GAPILE',17,38),('GAWEAP',25,43),('GAAIRC',34,43),('GAYARD',52,42),
            ('GAPOWR',21,40),('GAPOWR',37,38),('GAPOWR',40,43),*BRIDGE_GUARD)
    vehicles = (('CMIN',15,39),('FV',33,35),
                *(('MTNK',u,v) for u in (21,23,25,27) for v in (35,37)))
    infantry = (('ENGINEER',19,36),('SPY',20,36))
    deposits = ((34,20,5,False),(11,33,4,False))
    drills = ((21,8),(29,8),(36,8),(37,14))
    # Reserve ore behind the factories and on the east side of the refinery.
    north_fields = ((22,8,9,2.7),(34,8,8,2.7),(35.5,12,2.7,3))
    rebuild_order = ()
    production = AI

    @classmethod
    def command_for(cls, waypoint):
        return ORANGE if cls.partner_sites and waypoint==23 else RED

    def configure_enemy(self, country, data):
        super().configure_enemy(country,data)
        if self.partner_sites:
            data.update(Color='Orange' if country==ORANGE else 'DarkRed',
                        Allies=','.join(c+' House' for c in self.enemy_countries))

    def register_objectives(self,trigger,act,wave_start):
        super().register_objectives(trigger,act,wave_start)
        if self.trial_end is not None:
            if type(self.trial_end) is not int or self.trial_end<=0 or self.goals.destroy!=GOALS.destroy:
                raise ValueError('timed observation needs a positive delay and the standard exercise goal')
            # Use the normal end-of-exercise flag. Do not destroy the reactor or alter production.
            label = 'End observation'
            trigger(self.ids.claim_block(1,label,70),label,[(13,self.trial_end)],[act(56,0)])

    def landscape(self):
        # The 2x2 shore tiles meet at (2a-1,2b-1). Straight banks at the bridge.
        def wet(a,b):
            u,v = uv((2*a-1,2*b-1),self.width)
            center = 26.75+max(-1,min(1,b-34))
            return u>=45 or abs(v-center)<2
        span = (self.width+self.height)//2+2
        self.stamp_water({p for p in box(0,0,span,span) if wet(*p)})
        for p,(index,sub) in self.naval_island.items():
            if self.tiles[p]['index'] not in range(314,319):
                raise ValueError(f'naval island overlaps the bank at {p}')
            self.set_tile(p,index,sub)
        for name,(_,u,v) in PADS.items():
            if name=='NAYARD':
                continue
            x,y,w,h = self.foundation(name,u,v)
            for p in box(x-1,y-1,w+2,h+2):
                self.set_tile(p,734)
        for u,v in ((7,15),(7,16),(8,16),(7,18),(8,19),(7,22),(8,22),
                    (39,15),(40,16),(41,16),(40,17),(40,31),(41,31),
                    (40,32),(39,32),(38,37),(39,38),(40,38),(41,40),
                    (7,46),(8,47),(9,47),(28,47),(29,47),(30,46)):
            self.trees[xy(u,v,self.width)] = 'TREE06'

    def structure(self, house, name, u, v, tag='None', *, pave=True):
        if house==RED and (name,u,v) in self.field_sites:
            pave = False
        super().structure(house,name,u,v,tag,pave=pave)

    def place_objects(self):
        self.field_cells = {p for site in self.field_sites for p in box(*self.foundation(*site))}
        self.sections['General'] = 'CampaignMoneyDeltaEasy=0\nCampaignMoneyDeltaHard=0'
        if self.close_enough is not None:
            self.sections['General'] += f'\nCloseEnough={self.close_enough}'
        if self.target_yard_strength is not None:
            self.sections['GAYARD'] = f'Strength={self.target_yard_strength}'
        if self.target_conyard_strength is not None:
            self.sections['GACNST'] = f'Strength={self.target_conyard_strength}'
        if self.skip_min_defense:
            # Timed garrisons are not marked IsBaseDefense. Test the AI
            # prerequisite without changing the squad or the factory queue.
            self.sections['General'] += '\nUseMinDefenseRule=no'
        if self.scripted_miners:
            # Use the same native harvesting threshold across scripted order trials.
            self.sections['IQ'] = f'Harvester={self.production.iq+1}'
        super().place_objects()
        # Add the partner without changing the common ground or ore layout.
        for site in self.partner_sites:
            self.structure(ORANGE,*site,pave=False)
        for u,v in self.partner_miners:
            self.unit(ORANGE,'HARV',u,v,task='Harvest')
        for site in (*self.bridge_guards,*self.naval_guards):
            self.unit(self.player,*site,task='Guard')

    def scatter(self):
        # Skipping even an empty cell at the ore margin changes later random draws.
        # Reproduce the base field first. Layout checks reject any actual overlap.
        self.busy.difference_update(self.field_cells)
        try:
            return super().scatter()
        finally:
            self.busy.update(self.field_cells)

    def finish_ground(self, masks):
        super().finish_ground(masks)
        # Keep the original ore locations and terrain transitions. Enrich only
        # the AI bank and use a separate random stream for the reserve fields.
        bridge_v = self.points[98][1]
        for p,(kind,_) in self.ore.items():
            if uv(p,self.width)[1]<bridge_v:
                self.ore[p] = kind,11
        rng = Random(self.seed)
        left,top,width,_ = self.local
        for p,tile in self.tiles.items():
            if tile['index'] or p in self.protected or p in self.trees or not self.available(p):
                continue
            u,v = uv(p,self.width)
            if not (left<=u<left+width and top<=v<bridge_v):
                continue
            if any(near((x,y),rx,ry,p,self.width)<1 for x,y,rx,ry in self.north_fields):
                self.ore[p] = rng.randint(102,113),11

    @classmethod
    def validator(cls,m,spec):
        from missions.validators.trials import validate_trial
        validate_trial(m, cls, LAB_SITE)

    @classmethod
    def charts(cls,spec,m,preview,paths,times):
        from missions.rendering.trials import field_chart
        yield '作战简报.png', field_chart(m,cls,preview)


def configure(case='base', extra=()):
    """Use an isolated class config for the common pipeline, never mutate the shared field."""
    plan = CASES[case]
    requested = set(plan.buildings).union(extra)
    unknown = requested.difference(PADS)
    if unknown:
        raise ValueError(f'unknown AI buildings: {sorted(unknown)}')
    for building,pad in plan.extra_sites:
        if pad in requested:
            raise ValueError(f'{case} uses the {pad} pad for {building}')
    partner = plan.settings.get('partner_sites',())
    for name in requested:
        if any(PADS[name][1:]==site[1:] for site in partner):
            raise ValueError(f'{case} uses the {name} pad for the second base')
    sites = tuple((n,n) for n in PADS if n in requested) + plan.extra_sites
    field = plan.settings.get('field_sites',())
    equipment = tuple(n for n,_ in sites) + tuple(n for n,_,_ in (*field,*partner))
    # The normal victory target is the reactor. Its timed loss must leave the trial running.
    fixed = (REACTOR,) if REACTOR in plan.settings.get('defense_loss_times',{}) else ProvingGround.defenses
    settings = dict(case=case, equipment=equipment, **plan.settings,
                    defenses=(*fixed,*((n,*PADS[pad][1:]) for n,pad in sites),*field),
                    header=f'; Allied proving ground | {case} | {",".join(equipment) or "none"}\n\n')
    return type('ProvingGroundSetup',(ProvingGround,),settings)
