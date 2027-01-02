"""Object placement on land and water, with conservative factory clearances."""
from .terrain import box, uv, xy
from .naval import SHIPS, YARDS, open_water

# Layout pads also define how legacy UV coordinates map to the upper left
# corner. Do not use these estimates alone to determine physical occupancy.
PADS = {'GAYARD':(4,4),'NAYARD':(4,4),
               'GACNST':(4,4),'GAPOWR':(2,2),'GAREFN':(4,4),'GAPILE':(2,3),'GAPILL':(1,1),
               'NACNST':(4,4),'NADEPT':(4,4),'NAREFN':(4,4),
               'NANRCT':(4,4),'NAPOWR':(2,2),'NATECH':(3,3),'NARADR':(2,2),'NAHAND':(3,3),'NAWEAP':(4,4),
               'NAFLAK':(1,1),'NALASR':(1,1),'TESLA':(1,1),'CAOILD':(2,2),'CAOUTP':(3,3),
               'CATHOSP':(3,3),'CAAIRP':(5,4),'CAFARM01':(3,3),
               'GAWEAP':(4,5),'ATESLA':(1,1),'GAAIRC':(4,4),'NASAM':(2,2),'GTGCAN':(2,2),'CAFARM02':(1,1),
               **{f'CAHSE0{n}':(3,3) for n in range(1,5)}}

# Stock RA2 1.006 art.ini Foundation, after resolving rules.ini Image aliases.
# Coordinates are raw X,Y. NASAM occupies one cell, even though we reserve four.
FOUNDATIONS = {
    **PADS,
    'GAREFN':(4,3), 'GAPILE':(3,2), 'NADEPT':(4,3), 'NAREFN':(4,3),
    'NAPOWR':(3,2), 'NAHAND':(2,2), 'NAWEAP':(5,3), 'CAOUTP':(4,3),
    'CATHOSP':(6,4), 'CAAIRP':(3,3), 'CAFARM01':(2,2), 'GAWEAP':(5,3),
    'GAAIRC':(3,2), 'NASAM':(1,1), 'CAHSE01':(3,2), 'CAHSE02':(3,2),
    'CAHSE03':(3,4), 'CAHSE04':(3,2),
}


def _object_cell(label,u,v,width):
    x,y = xy(u,v,width)
    # A pair of half steps in preview UV also maps to a whole game cell.
    if x!=int(x) or y!=int(y):
        raise ValueError(f'{label} at {u,v} is between map cells')
    return int(x),int(y)


def anchor(name,u,v,width):
    w,h = PADS[name]
    x,y = _object_cell(f'building {name}',u,v,width)
    return x-(w-1)//2,y-(h-1)//2


def factory_exit(x,y):
    """First clear tile past the east edge of a Soviet vehicle factory."""
    return x+FOUNDATIONS['NAWEAP'][0],y+1


class Placement:
    placement_sizes = PADS

    def available(self, p):
        t = self.tiles.get(p)
        return (t and t['level']==0 and t['index'] in (0,293,294,734,298,299,300,301,302,303,305,306)
                and p not in self.busy)

    def foundation(self, name, u, v):
        w,h = self.placement_sizes[name]
        x,y = anchor(name,u,v,self.width)
        left,top,width,height = self.local
        for p in box(x,y,w,h):
            a,b = uv(p,self.width)
            if not (left<=a<left+width and top<=b<top+height):
                reason = 'outside LocalSize'
            elif p in self.busy:
                reason = 'occupied'
            elif p in self.ore or p in self.trees:
                reason = 'ore or tree'
            elif name in YARDS:
                if open_water(self.tiles,p):
                    continue
                reason = 'yard needs open water'
            elif self.tiles[p]['level'] or self.tiles[p]['index'] not in (0,734):
                reason = 'terrain'
            else:
                continue
            raise ValueError(f'building {name} at {u,v}: {reason} at XY={p} UV={a,b}')
        return x,y,w,h

    def structure(self, house, name, u, v, tag='None', *, pave=True):
        house = self.owner_at(house,u)
        x,y,w,h = self.foundation(name,u,v)
        self.busy.update(box(x,y,w,h))
        self.buildings.append(f'{house} House,{name},256,{x},{y},64,{tag},1,0,1,0,0,None,None,None,0,0')
        if pave and name not in YARDS and name not in ('CAOILD','CAOUTP','CATHOSP'):
            for p in box(x-1,y-1,w+2,h+2):
                t = self.tiles.get(p)
                if t and not t['index'] and not t['level'] and p not in self.ore and p not in self.trees:
                    self.set_tile(p,734)

    def physical_cells(self):
        cells = set(self.deck)
        for row in (*self.buildings,*self.units,*self.troops):
            _,name,_,x,y,*_ = row.split(',')
            cells.update(box(int(x),int(y),*FOUNDATIONS.get(name,(1,1))))
        return cells

    def clear_foundation_trees(self):
        for row in self.buildings:
            _,name,_,x,y,*_ = row.split(',')
            for p in box(int(x),int(y),*FOUNDATIONS[name]):
                self.trees.pop(p,None)

    def unit_cell(self,name,p):
        if name in SHIPS:
            return p not in self.busy and open_water(self.tiles,p)
        return self.available(p)

    def unit(self,side,name,u,v,foot=False,task=None,tag='None',*,recruitment=(1,0),health=256):
        # Maps store the fraction of full strength in 256ths, not hit points.
        if type(health) is not int or not 1<=health<=256:
            raise ValueError('initial health must be an integer from 1 to 256')
        # The two trailing map fields correspond to teams with Autocreate=no/yes.
        if (not isinstance(recruitment,tuple) or len(recruitment)!=2
                or any(type(bit) is not int or bit not in (0,1) for bit in recruitment)):
            raise ValueError('expected two binary recruitment flags')
        flags = f'{recruitment[0]},{recruitment[1]}'
        p = _object_cell(f'unit {name}',u,v,self.width)
        if not self.unit_cell(name,p) or p in self.trees or p in self.ore:
            raise ValueError(f'unit {name} at {u,v} blocked {self.tiles.get(p)}')
        self.busy.add(p)
        x,y = p
        side = self.owner_at(side,u)
        facing = 32 if side==self.player else 144
        task = task or ('Guard' if side==self.player else 'Area Guard')
        head = f'{side} House,{name},{health},{x},{y}'
        if foot:
            self.troops.append(f'{head},1,{task},{facing},None,0,-1,0,{flags}')
        else:
            self.units.append(f'{head},{facing},{task},{tag},0,-1,0,-1,{flags}')
