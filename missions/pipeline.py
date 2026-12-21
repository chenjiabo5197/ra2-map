"""One export and validation pipeline for temporary trials, tests and published maps."""
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile

from ra2map import maplib as ml, render_minimap as rm
from ra2map.naval import NAVAL, SHIPS
from ra2map.terrain import xy
from .checks import around, flood, inspect_layout, require, sections, verify_rebuild
from .core import generate
from .order_checks import verify_orders
from .registry import for_class


def standard_checks(m,cls):
    """One connected mainland, optional island waypoints and a navigable sea."""
    sec = sections(m)
    basic = sec('Basic')
    require(basic['Name']==f'all{cls.number:02d}' and basic['Player']==cls.player+' House'
            and basic['NextScenario']=='' and basic['EndOfGame']=='yes'
            and basic['HomeCell']=='98'
            and basic['IgnoreGlobalAITriggers']==('yes' if cls.ignore_global_ai else 'no'),
            'standalone settings')
    player = sec(basic['Player'])
    require(player['Credits']==str(cls.credits) and player['PlayerControl']=='yes','wrong player')
    layout = inspect_layout(m,sec,cls)
    expected = dict(cls.points)
    expected.update(cls.oil_targets)
    expected.update({wp:site for wp,(site,_) in cls.mine_posts.items()})
    require(m.wp=={k:xy(*site,m.w) for k,site in expected.items()},'waypoint positions')
    land = flood(layout.land,m.wp[98])
    for wp in cls.island_points:
        land.update(flood(layout.land,m.wp[wp]))
    require(m.overlay.keys()<=land,'isolated ore')
    ships = [p for n,p in layout.units if n in SHIPS]
    water = [p for p in m.wp.values() if p in layout.sea]
    if not ships and not water:
        water = [q for name,cells,_ in layout.buildings if name in NAVAL
                 for p in cells for q in around(p) if q in layout.sea]
    sea = flood(layout.sea,(ships or water)[0]) if ships or water else set()
    for name,p,cells,building,_ in layout.objects:
        area = sea if name in NAVAL else land
        require(any(q in area for cell in cells for q in around(cell)) if building else p in area,
                f'unreachable {name} at {p}')
    if cls.production:
        for country in cls.enemy_countries:
            house = sec(country+' House')
            require(house['IQ']==str(cls.production.iq) and house['PlayerControl']=='no'
                    and house['Credits']==str(cls.production.credits),
                    'inactive factory owner')
            verify_rebuild(m,sec,country,cls.rebuild_order)
        if cls.production.miners_per_refinery is not None:
            require(sec('IQ').get('Harvester')=='1' and sec('General').get('HarvestersPerRefinery')==
                    str(cls.production.miners_per_refinery),'native miner replacement')
    verify_orders(m,sec,land,sea,cls)
    return layout


def verify(path,cls):
    spec = for_class(cls)
    m = ml.Map(path)
    if cls.validator:
        result = cls.validator(m,spec)
        if result is not None:
            return result
    else:
        standard_checks(m,cls)
    paths = [[start,*cls.approaches[start]] for _,start,_ in cls.waves]
    return m,paths,[t for t,_,_ in cls.waves]


def checked_generate(path,cls):
    for_class(cls)
    built = generate(path,cls)
    data,paths,times = verify(path,cls)
    require((data.tiles,data.overlay,data.terrain)==(built.tiles,built.ore | built.deck,built.trees),
            'map round-trip mismatch')
    return data,paths,times


def publish(spec, *, output=None):
    """Validate and render everything before replacing any published files."""
    folder = Path(output) if output is not None else spec.out
    folder.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        tmp = Path(temp)
        path = tmp/spec.filename
        m,paths,times = checked_generate(path,spec.cls)
        preview = rm.render(m,12,True)
        preview.save(tmp/'preview.png')
        rm.render(m,12,True,terrain_only=True).save(tmp/'地形与资源.png')
        rm.render(m,6).save(tmp/'完整地图.png')
        if spec.cls.charts:
            for name,chart in spec.cls.charts(spec,m,preview,paths,times):
                chart.save(tmp/name)
        else:
            from .briefing import briefing
            briefing(m,spec.cls,preview).save(tmp/'作战简报.png')
        if spec.playtest:
            entry = tmp/'独立试玩'/'all01t.map'
            entry.parent.mkdir()
            copyfile(path,entry)
        for src in tmp.rglob('*'):
            if src.is_file():
                dest = folder/src.relative_to(tmp)
                dest.parent.mkdir(exist_ok=True)
                src.replace(dest)
    print(f'{folder} | {len(m.tiles)} tiles, {len(m.objects)} objects, '
          f'{len(m.overlay)-len(spec.cls.deck)} resources, {len(paths)} scripted waves')
    return folder/spec.filename
