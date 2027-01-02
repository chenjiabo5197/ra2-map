"""South Bay. Keep a second layer of flak away from ships engaging the hulls."""
from missions.levels.bay_lakes import LAKE_ESCORTS
from missions.levels.bay_rally import RichSectorWatch


# UV, west to east. Score overlapping fire before release on approaches to
# cannons and cruisers, discounting ships in gun range of the launch point.
# Keep two Scorpions covering the ASW release circle of every starting sub.
LAKE_FLAK = (
    (15,71),(17,67),(25,82),(13,80),(15,80),(25,66),(30,70),(33,75),(27,80),(30,78),(35,67),(16,82),(21.5,65.5),
    (51,79),(68,71),(64,74),(57,80),(49,85),(74,84),(62,86),(70,76),(69,87),(74,88),(54,83),(76,76),(70,90),
    (93,74),(100,71),(95,76),(109,77),(98,86),(97,88),(118,76),(107,82),(115,76),(114,84),(108,89),(92,83),(118,80),
    (146,71),(150,65),(140,69),(140,77),(134,88),(137,86),(153,68),(155,78),(153,80),(132,88),(142,75),(140,83),
)

# Leave a torpedo contact on the west rim after pursuit. Cover the two
# northern gaps in the third lake even with a one-cell loss of reach.
SENTRY_SHIFTS = {(32,70):(33,70), (96,69):(95.5,69.5), (98,71):(97.5,70.5)}


class RichSectorScreen(RichSectorWatch):
    variant = 'rich-sector-screen'
    title = '南湾防线 · 内湖联防'
    header = RichSectorWatch.header.replace(RichSectorWatch.variant,variant)
    naval_guards = {
        **RichSectorWatch.naval_guards,
        'HYD': tuple(p for p in RichSectorWatch.naval_guards['HYD'] if p not in LAKE_ESCORTS['HYD']) + LAKE_FLAK,
        'SUB': tuple(SENTRY_SHIFTS.get(p,p) for p in RichSectorWatch.naval_guards['SUB']),
    }
