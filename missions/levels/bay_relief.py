"""After the western alarm, cover the gun line and threaten the Allied entrance."""
from missions.levels.bay_push import RichSectorPush


class RichSectorRelief(RichSectorPush):
    variant = 'rich-sector-relief'
    title = '区域防守版 · 炮群协防'
    header = RichSectorPush.header.replace(RichSectorPush.variant,variant)

    # A crossing releases the two road teams. Only loss of the original
    # western sentry releases the third. Keep the inner posts and clocks.
    # Hold once at the old forward battery while the road patrol is produced.
    # Time out even if the second factory is lost or no reinforcements arrive.
    intercept_staging = {14:(89,130)}
    patrol_points = {
        **RichSectorPush.patrol_points,
        89:RichSectorPush.patrol_points[77],
        77:(48,96), 78:(47,94),               # main battery
        26:(48,98), 27:(45,96), 28:(47,96),   # road on its southern side
        60:(48,93), 61:(48,90),               # relief from the inland side
    }
    # Same four slots, immediate and recurring. No extra request is issued
    # when the team moves from the outer defenses to the power grid.
    flank_forces = {**RichSectorPush.flank_forces,14:((2,'V3'),(2,'HTNK'))}
    flank_clear_defenses = frozenset({14})
