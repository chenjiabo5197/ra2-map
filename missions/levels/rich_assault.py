"""South Bay, retaining the rich-start economy and opening while changing factory orders."""
from dataclasses import replace

from missions.attack_branches import handoff_orders, northern_orders, verify_branches
from missions.levels.rich_start import RichStart
from missions.mechanics.coordination import AirPair
from missions.settings import OUTPUT_ROOT, RED
from missions.validators.common import require
from ra2map.terrain import xy

OUT = OUTPUT_ROOT / '南湾防线-协同进攻版'
SORTIE_OUT = OUTPUT_ROOT / '南湾防线-驻军独立版'


def coordinated_orders(base):
    # Preserve the original relief periods. Only the first requests move.
    starts = {'West armor post':533, 'East armor post':578,
              'West inner post':735, 'East inner post':795}
    guards = tuple(replace(g,first_at=starts[g.name]) if g.name in starts else g for g in base.guards)
    # 160 is a trial allowance from departure, not a guarantee of arrival.
    # Production and travel already consume most of the original 360-tick gap.
    orders, rounds = northern_orders(handoff_orders(base.assaults),160,follow_delay=60)
    # Match the proven first/second scout distinction in branch2split and branch2hold.
    opened = {'West armor','East armor','North air',rounds[0].scout}
    assaults = tuple(replace(o,only_target_house_enemy=False) if o.name in opened else o for o in orders)
    return replace(base,guards=guards,assaults=assaults,
                   air_pair=AirPair('North air','West armor',140)), rounds


class RichAssault(RichStart):
    variant = 'rich-assault'
    title = '协同进攻版'
    header = RichStart.header.rstrip()+'\n; South Bay | rich-assault\n\n'
    production, rounds = coordinated_orders(RichStart.production)
    flank_target_overrides = {**RichStart.flank_target_overrides,14:False}

    @classmethod
    def validator(cls,m,spec):
        from missions.air_audit import check_air_timing
        result = super().validator(m,spec)
        verify_branches(m,cls.rounds)
        check_air_timing(m,cls.production)
        # The two versions share their triggers and team definitions. Check the
        # older sentries by owner, type and original position, even on --verify.
        vehicles = {(owner,name,p):row for kind,owner,name,p,row in m.objects if kind=='Units'}
        for name,u,v in (*cls.armor,*cls.reserve_armor):
            key = (cls.owner_at(RED,u)+' House',name,xy(u,v,m.w))
            row = vehicles.get(key)
            overrides = cls.reserve_recruitment if (name,u,v) in cls.reserve_armor else cls.armor_recruitment
            flags = overrides.get((name,u,v),(1,0))
            require(row and row[6]=='Area Guard' and row[-2:]==list(map(str,flags)),
                    f'wrong armor recruitment or station at {name} {u,v}')
        return result

    @classmethod
    def charts(cls,spec,m,preview,paths,times):
        from missions.rendering.rich_start import assault_chart, defense_chart
        yield '作战简报.png',assault_chart(m,cls,preview)
        yield '防御推演.png',defense_chart(m,cls)


class RichSortie(RichAssault):
    """Apply the minezero comparison only to the original mobile garrison."""
    variant = 'rich-sortie'
    title = '驻军独立版'
    header = RichStart.header.rstrip()+'\n; South Bay | rich-sortie\n\n'
    armor_recruitment = {tuple(site):(0,0) for site in RichAssault.armor}
    reserve_recruitment = {site:(0,0) for site in RichAssault.reserve_armor}
