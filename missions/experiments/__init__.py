"""Ordered catalog for the shared proving ground."""

from missions.experiments.common import BASE, INTERCEPT
from missions.experiments.economy import MINERS_AND_OIL, ECONOMY
from missions.experiments.production import PRODUCTION
from missions.experiments.assault import BRANCH_CASES, V3_CASES, ASSAULT
from missions.experiments.air import AIR_GROUND_CASES, AIR
from missions.experiments.mines import MINES
from missions.experiments.bridge import BRIDGE
from missions.experiments.garrison import BRIDGE_SHARED_CASES, GARRISON
from missions.experiments.naval import NAVAL
from missions.experiments.joint import JOINT


RHINO_CASES = ('rhino4','rhino4open','rhino5','split5','split5guard','mineshared',*BRIDGE_SHARED_CASES,*AIR_GROUND_CASES)
GROUND_ATTACK_CASES = (*RHINO_CASES,*V3_CASES,*BRANCH_CASES)


def collect_cases(*groups):
    """Keep the CLI display order and reject collisions between experiment groups."""
    cases = {}
    for group in groups:
        conflicts = cases.keys() & group.keys()
        if conflicts:
            raise ValueError(f'duplicate trial names: {sorted(conflicts)}')
        cases.update(group)
    return cases


CASES = collect_cases(
    BASE, PRODUCTION, ASSAULT, AIR, MINES, MINERS_AND_OIL, INTERCEPT, BRIDGE, GARRISON, ECONOMY, NAVAL, JOINT,
)
