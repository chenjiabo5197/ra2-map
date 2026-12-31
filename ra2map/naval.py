"""Naval placement rules shared by mission generation, checking and preview."""

YARDS = frozenset(('GAYARD','NAYARD'))
SHIPS = frozenset(('SUB','HYD','DRED','SAPC','DEST','LCRF','AEGIS','CARRIER','DLPH'))
NAVAL = SHIPS | YARDS


def open_water(tiles, p):
    # The campaign recorder only needs the unit IDs, not the map codec.
    from .maplib import terrain_kind
    tile = tiles.get(p)
    return bool(tile and tile['level']==0 and terrain_kind(tile['index'])=='water')
