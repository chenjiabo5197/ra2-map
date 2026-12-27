"""Reusable destroy, protect and reveal objectives for the Allied campaign."""
from dataclasses import dataclass

from missions.settings import BLUE, RED, TEMPLATE
from ra2map.triggers import team_waypoint
from ra2map import maplib as ml


@dataclass(frozen=True)
class Objectives:
    # Required targets are (building, waypoint, flag). Optional targets reveal a waypoint.
    destroy: tuple[tuple[str,int,str], ...]
    protect: tuple[tuple[str,int,str], ...] = ()
    reveal_on_loss: tuple[tuple[str,int,str,int], ...] = ()
    victory: str = 'Mission complete'
    reveal_all: bool = False
    focus: int = 98

    @property
    def targets(self):
        return self.destroy + tuple(site[:3] for site in self.reveal_on_loss)

    def place(self,mission):
        sites = self.targets + self.protect
        if not self.destroy:
            raise ValueError('declare a victory objective or provide a custom goal handler')
        mission.site_start = mission.ids.claim_block(len(sites),'Objective sites')
        for i,(name,wp,_) in enumerate(sites):
            owner = BLUE if i>=len(self.targets) else RED
            mission.structure(owner,name,*mission.points[wp],tag=f'0200{mission.site_start+i:04d}')

    def register(self,mission,trigger,act):
        for i,(_,_,name) in enumerate(self.targets):
            actions = [act(56,i)]
            if i>=len(self.destroy):
                actions.append(act(17,self.reveal_on_loss[i-len(self.destroy)][3]))
            trigger(mission.site_start+i,name,[(48,0)],actions)
        for i,(_,_,name) in enumerate(self.protect,len(self.targets)):
            trigger(mission.site_start+i,name,[(48,0)],[act(68)])
        countries = ml.sections(TEMPLATE.read_text(encoding='ascii'))['Countries']
        player = next(k for k,v in ml.entries(countries) if v==mission.player)
        trigger(mission.end_start,'Allies lost',[(11,player)],[act(68)])
        trigger(mission.end_start+1,self.victory,[(36,i) for i in range(len(self.destroy))],
                [act(113,1),act(21,'EVA_MissionAccomplished',6),act(67)])
        camera = 'CU' if self.focus==98 else team_waypoint(self.focus)
        sight = [act(16)] if self.reveal_all else [act(17,wp) for wp in mission.reveal]
        trigger(mission.end_start+2,'Begin',[(13,0)],
                [act(112,self.focus,wp=camera),act(21,'EVA_EstablishBattlefieldControl',6),*sight])
        # These INI rules affect the entire type, including any non-objective instances.
        for name in dict.fromkeys(n for n,_,_ in self.protect+self.destroy):
            mission.sections[name] = 'Capturable=no\nUnsellable=yes'
