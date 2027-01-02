"""South Bay. Independent inner lake escorts behind the two outer bay alarms."""

from missions.levels.bay_relief import RichSectorRelief


# UV positions, grouped west to east. Keep the cruiser line on the shore side.
# Four new subs in each lake can move out to meet a surface raid.
# The rest cover the water even when the reaction group follows a decoy.
REACTION = (
    (15,74),(21,69),(18,82),(35,70),
    (56,76),(66,72),(70,82),(72,90),
    (93,80),(103,75),(117,72),(113,81),
    (144,65),(144,77),(135,86),(151,79),
)
LAKE_ESCORTS = {
    'SUB': REACTION + (
        (29,68),(10,82),(16,65),(12,66),(24,70),(10,77),(12,70),(21,78),(19,67),
        (65,79),(65,68),(58,74),(63,82),(53,79),(69,74),(63,88),(62,69),(61,79),
        (106,76),(96,69),(100,83),(109,75),(119,74),(98,71),(94,88),(114,72),(102,90),
        (148,65),(156,84),(157,72),(138,84),(144,72),(157,81),(151,74),(156,67),(142,80),
    ),
    'DEST': (
        (25,72),(14,78),(14,67),(25,75),(19,80),(33,68),(16,69),
        (54,81),(71,88),(66,70),(70,78),(59,84),(60,74),(67,84),
        (97,79),(111,76),(110,79),(99,88),(117,74),(107,87),(99,73),
        (146,74),(136,84),(155,81),(155,76),(158,68),(144,79),(148,68),
    ),
    'HYD': (
        (23,75),(12,81),(14,65),(32,72),(30,70),(11,72),(18,69),(23,82),(15,80),
        (70,76),(51,79),(68,88),(62,73),(58,82),(69,90),(71,80),(63,71),(56,85),(63,84),
        (98,86),(115,74),(102,78),(107,82),(93,74),(95,92),(115,76),(107,89),(100,71),(93,82),
        (146,65),(155,78),(137,86),(150,67),(144,74),(153,80),(134,88),(157,70),(142,78),
    ),
}


class RichSectorLakes(RichSectorRelief):
    variant = 'rich-sector-lakes'
    title = '海空联防版 · 内湖护航'
    header = RichSectorRelief.header.replace(RichSectorRelief.variant,variant)
    # No new production. The shipyards cannot reach these four bodies of water.
    naval_guards = {n:sites+LAKE_ESCORTS[n] for n,sites in RichSectorRelief.naval_guards.items()}
    mobile_subs = RichSectorRelief.mobile_subs.union(REACTION)
