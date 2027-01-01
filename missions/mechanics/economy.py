"""House finances, difficulty transfers, mining rules and engine-driven rebuilding."""
from typing import NamedTuple
from ra2map import maplib as ml
from missions.settings import GRAY, RED, kv


class DepotGroup(NamedTuple):
    owner: str
    building: str
    grant: int
    fixed: int
    sites: tuple[tuple[int,int], ...]


class DepotRules:
    """Use a single-house depot list or supply one plan for each factory owner."""

    def depot_groups(self):
        if self.depot_plan and self.depots:
            raise ValueError('choose one of depots or depot_plan')
        return self.depot_plan or ((DepotGroup(RED,'CAFARM02',5000,2,self.depots),) if self.depots else ())

    def place_depots(self, mission):
        groups = self.depot_groups()
        owners = {g.owner for g in groups}
        ordinary = set(self.without_depots)
        if owners & ordinary or owners | ordinary != set(mission.enemy_countries):
            raise ValueError('specify a depot group or ordinary ore income for each enemy country')
        count = sum(3*fixed for _,_,_,fixed,_ in groups)
        mission.depot_start = mission.ids.claim_block(count,'Soviet ore depots',60)
        num = mission.depot_start
        for owner,building,_,fixed,sites in groups:
            if len(sites)!=4*fixed:
                raise ValueError('expected 1:1:2 base, normal and hard silos')
            for i,(u,v) in enumerate(sites):
                if i<fixed:
                    mission.structure(owner,building,u,v)
                else:
                    mission.structure(GRAY,building,u,v,f'0200{num:04d}')
                    num += 1

    def register_depots(self, mission, indices, trigger, act):
        # Each participating house needs the same ore multiplier. Split the startup
        # grant among owners so that the total difficulty budget stays constant.
        groups = self.depot_groups()
        fixed = groups[0][3]
        if fixed<=0 or 50%fixed or any(count!=fixed for _,_,_,count,_ in groups):
            raise ValueError('all houses must use the same number of fixed ore depots dividing 50')
        mission.sections['General'] = kv(dict(
            CampaignMoneyDeltaEasy=0,CampaignMoneyDeltaHard=0,PurifierBonus=f'{50//fixed}%'))
        num = mission.depot_start
        for owner,building,grant,_,_ in groups:
            mission.sections[building] = kv(dict(
                TechLevel=11,OrePurifier='yes',Powered='no',Power=0,NeedsEngineer='no',
                ProduceCashStartup=grant,ProduceCashAmount=0,ProduceCashDelay=0,
                Capturable='no',Unsellable='yes',AIBuildThis='no',BaseNormal='no',
                Selectable='yes',Insignificant='no'))
            for i in range(3*fixed):
                trigger(num,f'Ore depot {num-mission.depot_start+1}',[(13,0)],
                        [act(14,indices[owner])],owner=owner,
                        difficulties='0,1,1' if i<fixed else '0,0,1')
                num += 1


def configure_mining(mission,miners_per_refinery):
    """Native miner replacement needs neither an alarm line nor a cash trigger."""
    if miners_per_refinery is None:
        return
    mission.sections['IQ'] = 'Harvester=1'
    settings = dict(ml.entries(mission.sections.get('General','')))
    settings['HarvestersPerRefinery'] = miners_per_refinery
    mission.sections['General'] = kv(settings)


def rebuild_nodes(buildings, order, country):
    """Rebuild only the configured building types, using original foundation origins."""
    red = [row.split(',') for row in buildings
           if row.startswith(country+' House,')]
    rank = {name:i for i,name in enumerate(order)}
    sites = [(rank[row[1]],row[1],int(row[3]),int(row[4])) for row in red
             if row[1] in rank]
    sites.sort()
    return [(name,x,y) for _,name,x,y in sites]
