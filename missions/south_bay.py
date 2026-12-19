"""South Bay variant of Snow Echo. Keep the original north and fortify a single land entrance."""
import math

from .snow_echo import OUTPUT_ROOT, Mission, POINTS, box, uv

OUT = OUTPUT_ROOT / '01-雪原回声-防守反击'


class SouthBay(Mission):
    variant = 'defense'
    points = {
        **POINTS, 2:(22,53), 5:(47,53), 6:(34,62),
        11:(34,56), 12:(35,80), 13:(35,72), 98:(34,69), 99:(34,70)
    }
    reveal = (98,6,7,8,9,10,12)
    credits = 80
    cut_supply = True
    # Event 13 parameters. Never spawn two lanes together. No siege launchers at the gate.
    waves = [
        (165,0,[(6,'E2'),(2,'FLAKT')]),
        (295,3,[(3,'HTNK'),(1,'HTK')]),
        (430,0,[(4,'HTNK'),(2,'HTK')]),
        (570,3,[(5,'HTNK'),(1,'HTK')]),
        (720,0,[(1,'APOC'),(4,'HTNK')]),
        (875,3,[(2,'APOC'),(4,'HTNK'),(1,'HTK')]),
    ]
    reserve = (960,12,[(2,'SREF'),(2,'MTNK')])
    approaches = {0:(1,2,11,6), 3:(4,5,11,6), 12:(13,)}
    ridges = [(10,20,10,14),(27,17,10,8),(36,29,6,6),(56,20,8,8),
              (75,13,14,12),(11,75,10,10),(63,76,12,8),(74,78,10,10)]
    base = [
        ('GAPILL',32,63),('GAPILL',36,63),('ATESLA',32,66),('ATESLA',36,66),
        ('GAPOWR',29,69),('GAPOWR',40,69),('GAPOWR',40,78),
        ('GAPILE',31,70),('GAWEAP',38,72),('GACNST',31,75),
        ('GAREFN',25,73),('GAREFN',45,74),('GAAIRC',26,79),
    ]
    vehicles = [
        ('MTNK',33,68),('MTNK',35,68),('MTNK',32,69),('MTNK',36,69),
        ('FV',30,67),('FV',38,67),('CMIN',22,73),('CMIN',48,74),
    ]
    infantry = [
        ('E1',32,64),('E1',36,64),('E1',33,65),('E1',35,65),
        ('E1',31,67),('E1',37,67),('ENGINEER',29,72),('ENGINEER',30,72),
        ('ENGINEER',31,72),('SPY',29,74),
    ]
    neutral = [
        ('CAOILD',9,34),('CAOILD',22,78),('CAOILD',60,53),('CATHOSP',53,32),
        ('CAOUTP',38,48),('CAAIRP',41,52),('CAHSE01',28,55),('CAHSE02',38,55),
        ('CAHSE04',19,45),('CAHSE02',21,47),('CAHSE01',13,35),
        ('CAHSE03',58,38),('CAHSE04',60,34),('CAFARM01',16,53),
    ]
    deposits = [(18,73,4,False),(52,74,4.6,False),(43,80,3,True),
                (27,52,3,True),(37,43,2,True),(72,30,3,False),
                (11,30,3,False),(59,15,4,True),(56,54,2,False)]

    def __init__(self):
        super().__init__()
        # Leave the causeway, vehicle exits and deployment area free of trees.
        self.protected.update(
            p for p in self.tiles
            if (30<=uv(p)[0]<=39 and 52<=uv(p)[1]<=68)
            or (20<=uv(p)[0]<=49 and 68<=uv(p)[1]<=78)
            or (31<=uv(p)[0]<=39 and 77<=uv(p)[1]<=83)
        )

    def highways(self):
        # Terminate both approaches before the new waterline with full-width end tiles.
        self.stamp(306,59,54,3,4)
        self.stamp(303,98,54,4,3)
        self.stamp(302,59,114,4,3)
        for x in range(62,98):
            self.stamp(293,x,54,1,3)
        for x in range(63,81):
            self.stamp(293,x,114,1,3)
        self.stamp(430,81,114,1,3)
        for y in range(58,114):
            self.stamp(294,59,y,3,1)
        for y in range(57,92):
            self.stamp(294,99,y,3,1)
        self.stamp(433,99,92,3,1)

    def stamp_water(self,wet):
        # Extend beyond both map edges so even a unit outside LocalSize has no land detour.
        for a,b in box(0,0,89,89):
            u,v = uv((2*a,2*b))
            if 30.5 < u < 38.5:
                continue
            top = 58.8 + 1.4*math.sin((u-26)/4) + .55*math.cos(u/2)
            bottom = 65.4 + 1.0*math.sin(u/3) + .55*math.cos(u/2)
            if u<14 or u>56:
                bottom += min(5,abs(u-35)*.13)
            if top<=v<=bottom:
                wet.add((a,b))
        super().stamp_water(wet)

    def landscape(self):
        super().landscape()
        # Flat continuous paving on the causeway. Leave all shoreline subtiles intact.
        for p,t in self.tiles.items():
            u,v = uv(p)
            if t['index']==0 and 32.5<=u<=35.5 and 56<=v<=71:
                self.set_tile(p,734)


if __name__=='__main__':
    from .build_echo import build
    build(defense=True)
