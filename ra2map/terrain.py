"""Isometric coordinates and deterministic SNOW terrain construction."""
from . import maplib as ml

# Defaults preserve the old coordinate helpers for callers working on 84 x 90 maps.
W, H = 84, 90
# Corners of a 2 x 2 shore tile, in raw X,Y order. One bit per wet vertex.
SHORE = {1:125, 2:123, 3:105, 4:127, 5:113, 7:111, 8:121,
         10:97, 11:103, 12:89, 13:119, 14:95}


def xy(u, v, width=W):
    return u+v+1, width-u+v


def uv(p, width=W):
    return ml.project(*p, width)


def wood_bridge(start, end):
    """Intact low wooden bridge. Both endpoints are center cells on dry land in raw XY."""
    x,y = start
    dx,dy = end[0]-x,end[1]-y
    if dx<0 or dy<0 or bool(dx)==bool(dy) or dx+dy<2:
        raise ValueError('wood bridge needs a positive X or Y span with two ends')
    first,plank,last = (94,74,92) if dx else (96,83,98)
    deck = {}
    for i in range(dx+dy+1):
        tile = first if i==0 else last if i==dx+dy else plank+(i-1)%4
        for frame in range(3):
            offset = frame-1
            p = (x+i,y+offset) if dx else (x+offset,y+i)
            deck[p] = tile,frame
    return deck


def box(x, y, w, h):
    for j in range(y, y+h):
        for i in range(x, x+w):
            yield i, j


def near(center, rx, ry, p, width=W):
    u, v = uv(p,width)
    return ((u-center[0])/rx)**2 + ((v-center[1])/ry)**2


def new_terrain(width=W,height=H):
    if width+height>ml.STRIDE:
        raise ValueError('map exceeds overlay bounds')
    tiles = {}
    for v in range(height):
        for col in range(2*width-1):
            x, y = col//2 + col%2 + v + 1, width-col//2 + v
            tiles[x, y] = dict(x=x, y=y, index=0, sub=0, level=0, ice=0)
    return tiles


class SnowTerrain:
    """Reusable terrain operations. A level supplies its own roads and shoreline."""
    ridges = forests = deposits = ()
    tree_density, scattered = .39, .015

    def highways(self):
        pass

    def river(self):
        pass

    def tree_zone(self,u,v):
        x,y,w,h = self.local
        return x<=u<x+w and y<=v<y+h

    def set_tile(self, p, i, sub=0, z=0):
        self.tiles[p].update(index=i, sub=sub, level=z)

    def stamp(self, i, x, y, w, h):
        for sub, p in enumerate(box(x,y,w,h)):
            if p in self.tiles:
                if self.tiles[p]['index']:
                    raise ValueError(f'tile overlap {p} {i}')
                self.set_tile(p, i, sub)

    def stamp_water(self,wet):
        span = (self.width+self.height)//2+2
        for a, b in box(0,0,span,span):
            mask = sum(1<<i for i,q in enumerate(box(a,b,2,2)) if q in wet)
            if mask == 0:
                continue
            index = self.rng.randint(314,318) if mask==15 else SHORE[mask]
            self.stamp(index,2*a-1,2*b-1,2,2)

    def mesa(self, u, v, w, h):
        # Height 4 on the plateau. The north and west cliff faces have no low row.
        x, y = xy(u,v,self.width)
        x, y = x-w//2, y-h//2
        r, b = x+w-1, y+h-1
        assert w%2==h%2==0
        for p in box(x,y,w+1,h+1):
            if self.tiles[p]['index']:
                raise ValueError(f'cliff overlap {u,v} at {uv(p,self.width)}')
        for p in box(x,y,w,h):
            self.set_tile(p,0,z=4)
        def place(i, px, py, cells):
            for dx,dy,sub,z in cells:
                self.set_tile((px+dx,py+dy),i,sub,z)
        place(75,x,y,[(0,0,0,4),(1,0,1,4),(0,1,2,4)])
        place(49,x,b-1,[(0,0,0,4),(0,1,2,0),(1,1,3,4),(1,2,5,0)])
        place(69,r-1,y,[(0,0,0,4),(1,0,1,0),(1,1,4,4),(2,1,5,0)])
        self.set_tile((r,b),60)
        for a in range(x+2,r-1,2):
            place(self.rng.choice([71,72]),a,y,[(0,0,0,4),(1,0,1,4)])
            place(self.rng.randint(53,55),a,b,[(0,0,0,4),(1,0,1,4),(0,1,2,0),(1,1,3,0)])
        for j in range(y+2,b-1,2):
            place(self.rng.choice([83,84]),x,j,[(0,0,0,4),(0,1,1,4)])
            place(self.rng.randint(63,65),r,j,[(0,0,0,4),(1,0,1,0),(0,1,2,4),(1,1,3,0)])
        # Short end pieces close the two remaining front segments.
        for p,i,s,z in [((r-1,b),56,0,4),((r-1,b+1),56,1,0),
                        ((r,b-1),66,0,4),((r+1,b-1),66,1,0)]:
            self.set_tile(p,i,s,z)

    def landscape(self):
        self.highways()
        self.river()
        for spec in self.ridges:
            self.mesa(*spec)

    def scatter(self):
        rnd = self.rng
        left,top,w,h = self.local
        for u,v,r,gem in self.deposits:
            for p,t in self.tiles.items():
                if t['index'] or not self.available(p) or p in self.protected:
                    continue
                a,b = uv(p,self.width)
                if not (left<=a<left+w and top<=b<top+h):
                    continue
                d = ((a-u)/r)**2 + ((b-v)/(r*.78))**2
                if d<1.45 and d < .45 + rnd.random():
                    self.ore[p] = (30 if gem else rnd.randint(102,113),rnd.randint(6,11))
        masks = {}
        for p,t in self.tiles.items():
            if t['index'] or p in self.ore or p in self.busy or p in self.protected:
                continue
            u,v = uv(p,self.width)
            d = min(((u-a)/r)**2 + ((v-b)/s)**2 for a,b,r,s in self.forests) if self.forests else float("inf")
            if self.tree_zone(u,v) and rnd.random() < (self.tree_density*(1.25-d) if d<1.1 else self.scattered):
                self.trees[p] = rnd.choice(('TREE06','TREE11','TREE12','TREE06','TREE01'))
            if d < rnd.uniform(.63,1.08) or t['level']:
                masks[p] = 131 if (not t['level'] or d<.6) else 696
            elif any(self.tiles.get(q,{}).get('index',0) in range(89,131)
                     for q in box(p[0]-1,p[1]-1,3,3)):
                masks[p] = 713
        return masks

    def finish_ground(self, masks):
        for p,i in masks.items():
            if not self.tiles[p]['index']:
                self.set_tile(p,i,z=self.tiles[p]['level'])
        # LAT transition mask in the order south, west, north, east on the raw grid.
        for (x,y),t in self.tiles.items():
            if t['index'] or (x,y) in self.ore:
                continue
            adj = [masks.get(p) for p in [(x,y+1),(x-1,y),(x,y-1),(x+1,y)]]
            for base in (713,131,696,734):
                if base==734:
                    adj=[self.tiles.get(p,{}).get('index') for p in [(x,y+1),(x-1,y),(x,y-1),(x+1,y)]]
                mask = sum(1<<j for j,n in enumerate(adj) if n==base)
                if mask:
                    t['index'] = (749 if base==734 else base+1)+mask
                    break
