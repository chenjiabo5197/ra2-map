"""Naval placement rules shared by mission generation, checking and preview."""
from .maplib import terrain_kind

YARDS = frozenset(('GAYARD','NAYARD'))
SHIPS = frozenset(('SUB','HYD','DRED','DEST','LCRF','AEGIS','CARRIER','DLPH'))
NAVAL = SHIPS | YARDS


def open_water(tiles, p):
    tile = tiles.get(p)
    return bool(tile and tile['level']==0 and terrain_kind(tile['index'])=='water')
