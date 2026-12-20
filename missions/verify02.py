"""Read-back checks specific to Strait Blockade, including separate naval and land graphs."""
from collections import Counter

from ra2map import maplib as ml
from .checks import (around, flood, inspect_layout, nearby, require, sections,
                     verify_rebuild, wide_track)
from .order_checks import verify_orders
from .mission02 import Mission02, WEST, NORTH
from ra2map.naval import SHIPS, YARDS
from .registry import for_class, select
from .settings import BLUE, GRAY
from . import pipeline
from ra2map.placement import FOUNDATIONS
from ra2map.terrain import box, uv, xy


def verify_layout(m, sec, cls):
    require((m.w,m.h,m.local,m.theater)==(184,180,(6,10,172,160),'SNOW'),'map bounds')
    require(m.wp=={k:xy(*site,m.w) for k,site in cls.points.items()},'waypoint positions')
    layout = inspect_layout(m,sec,cls)
    flat,coords,objects = layout.flat,layout.coords,layout.objects
    land,sea,occupied = layout.land,layout.sea,layout.occupied
    home = flood(land,m.wp[98])
    island = flood(land,m.wp[25])
    channel = flood(sea,m.wp[3])
    require(home.isdisjoint(island) and m.overlay.keys()<=home,'mainland or resources disconnected')
    shore = {p for p in flat if m.kind(p)=='shore'}
    require(nearby(channel,shore,4) & {q for p in island for q in around(p)},'no island beach')
    prizes = set()
    for name,p,cells,building,house in objects:
        if name in SHIPS|YARDS:
            area = channel
        elif building and house==GRAY+' House' and 98<=coords[p][0]<=128 and 72<coords[p][1]<98:
            area = island
            prizes.add(name)
        else:
            area = home
        require(any(q in area for c in cells for q in around(c)) if building else p in area,
                f'unreachable {name} at {p}')
    require({'CAAIRP','CAOILD'}<=prizes,'island objectives')
    for l,r,t,b in cls.expansion_plots:
        plot = {p for p,(u,v) in coords.items() if l<=u<=r and t<=v<=b}
        require(plot<=home-occupied-m.overlay.keys() and
                all(m.kind(p) in ('snow','grass') for p in plot),'blocked expansion plot')

    # Allow diagonal paths across every obstacle except deep water, even outside LocalSize.
    closed = {p for p,(u,v) in coords.items() if m.kind(p)!='water' and
              not (75<=u<=77 and 110<=v<=142)}
    rear = flood(closed,m.wp[98],diagonal=True)
    require(all(m.wp[i] not in rear for i in (0,1,2,14,16,17)),'causeway bypass')
    require(all(p in rear for name,p,_,_,h in objects if h==BLUE+' House' and
                name in ('GACNST','GAWEAP','GAREFN','CMIN')),'base outside defenses')
    road = flood(wide_track(home),m.wp[0])
    require(all(m.wp[i] in road for i in (1,2,6,14,98)),'narrow causeway')
    water = wide_track(channel)
    # A path around the far side of the island cannot stand in for a blocked channel.
    for lane,mid,end in ((3,4,5),(11,12,13)):
        corridor = {p for p in water if not 77<=coords[p][1]<=95 or
                    (coords[p][0]<99 if lane==3 else coords[p][0]>129)}
        route = flood(corridor,m.wp[lane])
        require(all(m.wp[i] in route for i in (mid,end,15,22,23)),f'narrow channel {lane}')
    for i in (0,1,2,6,14,3,4,5,11,12,13,15,22,23,*range(16,22)):
        radius = 1 if 16<=i<=21 else 2
        x,y = m.wp[i]
        area = channel if i in (3,4,5,11,12,13,15,22,23) else home
        require(set(box(x-radius,y-radius,2*radius+1,2*radius+1))<=area-occupied,
                f'blocked rally or spawn {i}')
    return home,channel


def verify_bases(m,sec,home,cls):
    require(sec('IQ').get('Harvester')=='1' and sec('General').get('HarvestersPerRefinery')=='2',
            'native miner replacement')
    require(sec('Basic')['TiberiumGrowthEnabled']==sec('SpecialFlags')['TiberiumGrows']=='yes',
            'mine growth disabled')
    drills = {p for p,n in m.terrain.items() if n=='TIBTRE01'}
    require(drills=={xy(*site,m.w) for site in cls.drills},'missing drill')
    require('Prerequisite' not in sec('NANRCT'),'reactor dependency bypass')
    for country in (WEST,NORTH,BLUE):
        h = country+' House'
        data = sec(h)
        own = [(n,p,row) for _,owner,n,p,row in m.objects if h==owner]
        counts = Counter(n for n,_,_ in own)
        if country==BLUE:
            require(data['Credits']=='80' and data['PlayerControl']=='yes' and
                    data['Allies']==h and data['NodeCount']=='0','player settings')
            required = ('GACNST','GAWEAP','GAPILE','GAYARD','LCRF','DEST','DEST','GAREFN','GAREFN',
                        'GAPOWR','GAPOWR','GAPOWR','GAPOWR','GAAIRC','ATESLA','ATESLA','NASAM','NASAM')
            miner,refinery = 'CMIN','GAREFN'
        else:
            require(data['Credits']=='100' and data['IQ']=='5' and data['TechLevel']=='10' and
                    data['PlayerControl']=='no' and data['Country']==country and
                    set(data['Allies'].split(','))=={WEST+' House',NORTH+' House'},'Soviet house')
            required = ('NACNST','NANRCT','NAHAND','NAWEAP','NARADR','NATECH','NADEPT','NAREFN','NAREFN')
            require(counts['NAYARD']==int(country==NORTH),'wrong shipyard owner')
            require(all(cls.owner_at(NORTH,uv(p,m.w)[0])==country for _,p,_ in own),'wrong sector')
            order = ('NANRCT','NACNST','NAWEAP','NAHAND','NAREFN','NADEPT','NARADR','NATECH','NAYARD')
            verify_rebuild(m,sec,country,order)
            miner,refinery = 'HARV','NAREFN'
        require(counts>=Counter(required),f'missing industry for {country}')
        miners = {p for n,p,row in own if n==miner and row[6]=='Harvest'}
        require(len(miners)==counts[miner]==(2 if country==BLUE else 4),'inactive miner')
        served = set()
        for n,p,_ in own:
            if n==refinery:
                reach = nearby(box(*p,*FOUNDATIONS[n]),home,16)
                require(len(reach & m.overlay.keys())>=20 and reach & miners and
                        any(q in reach for d in drills for q in around(d)),f'isolated refinery {p}')
                served.update(reach & miners)
        require(served==miners,'miner disconnected from refinery')


def inspect_strait(m,cls):
    sec = sections(m)
    basic = sec('Basic')
    require(basic['Name']=='all02' and basic['Player']=='Alliance House' and basic['HomeCell']=='98'
            and basic['NextScenario']=='' and basic['EndOfGame']=='yes'
            and basic['IgnoreGlobalAITriggers']=='yes','standalone settings')
    require(cls.waves[0][0]>=165 and max(t for t,_,_ in cls.waves)<cls.reserve[0],'opening timing')
    require(Counter(n for _,_,n,_,_ in m.objects if n in YARDS|{'TESLA','NANRCT'})==
            Counter(GAYARD=1,NAYARD=1,TESLA=3,NANRCT=2),'coastal sites')
    home,sea = verify_layout(m,sec,cls)
    verify_bases(m,sec,home,cls)
    verify_orders(m,sec,home,sea,cls)


def verify(path,cls=Mission02):
    require(for_class(cls).cls is Mission02,'wrong mission verifier')
    return pipeline.verify(path,cls)[0]


def checked_generate(path,cls=Mission02):
    return pipeline.checked_generate(path,cls)[0]


if __name__=='__main__':
    spec = select(mission=2)
    m = verify(spec.out/spec.filename)
    print('PASS',len(m.tiles),'tiles,',len(m.objects),'objects,',len(m.overlay),'resources')
    print('PASS causeway, both channels, island, mining, rebuild plans, three economic branches')
    print('PASS opening and reserve, production loops, relief, alarms, 128 flag combinations')
