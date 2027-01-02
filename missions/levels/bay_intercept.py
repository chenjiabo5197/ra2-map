"""South Bay western perimeter patrol and loss-triggered relief."""
from dataclasses import replace

from missions.levels.rich_defense import RichDefense


class RichIntercept(RichDefense):
    """Compare the ore field patrol and the southern reserve on the same map."""
    variant = 'rich-intercept'
    title = '西岸截击版 · 区域防守'
    header = RichDefense.header.replace('rich-defense',variant)
    patrol_points = {
        **RichDefense.patrol_points,
        # The original breach team turns back along the ore field.
        26:(55.5,93.5), 27:(50.5,99.5), 28:(54,102),
        # Approach from the west, then sweep the southern shoulder.
        60:(39,105), 61:(33,106), 77:(54,104),
    }
    # Keep the rear reserve. Move only the existing forward relief order
    # from the inland flak track to a non-recruitable frontline Rhino.
    production = replace(RichDefense.production,guards=tuple(
        replace(g,on_loss=('HTNK',43,99),via=(61,77))
        if g.rally==14 and g.station==60 else g
        for g in RichDefense.production.guards))

    @classmethod
    def charts(cls,spec,m,preview,paths,times):
        from missions.rendering.rich_start import intercept_chart
        yield from super().charts(spec,m,preview,paths,times)
        yield '西岸截击.png',intercept_chart(m,cls,preview)
