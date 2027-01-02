"""Bounded Black Eagle observations for the original single-player campaign.

Full frames remain standard replay frames. Short bursts contain only selected
fields from objects whose class and identity the full sample already checked.
"""
from dataclasses import dataclass
import json
import struct
import time
from typing import NamedTuple

from .live_details import airborne, number

# Separate from diagnostic address zero and the reader's valid addresses (>= 65536).
BURST = 1
AA = {'NAFLAK','NASAM','AEGIS','HTK','APOC','FV','HYD'}
WATCH = AA | {'NANRCT','GTGCAN'}
MAX_OBJECTS = 64
SKIP_BURST = '空袭加采超出对象上限，保留常规采样'
PLAYER_FLIGHT = '玩家无队'


class Track(NamedTuple):
    name: str
    group: str
    hp: int
    x: int
    y: int
    height: int
    target: str
    ammo_hint: int | None = None  # Older burst samples do not carry this field.

    @property
    def xy(self):
        return ((self.x-128)/256,(self.y-128)/256)


@dataclass(frozen=True)
class Scan:
    frame: int
    span: int
    tracks: tuple
    partial: bool = False


def names(detail):
    labels = {p:name.split('(')[0] for p,name in detail.objects.items()}
    labels.update({p:f'BEAG#{number(obj,16)}' for p,obj in detail.aircraft.items()})
    return labels


def flight_group(detail, data):
    key = number(data,1220)
    if not key:
        return PLAYER_FLIGHT
    code,_ = detail.flight_teams[key]
    return f'{code}/{key:X}'


def selected(detail, labels):
    """Never follow an arbitrary target pointer. Use already identified objects."""
    targets = {number(data,552) for data in detail.aircraft.values()}
    for addr,data in detail.aircraft.items():
        yield addr,data,flight_group(detail,data)
    for addr in detail.objects:
        if addr in targets or labels[addr].split('#')[0] in WATCH:
            data = detail.records.get((addr,1056)) or detail.records.get((addr,1456))
            if data:
                yield addr,data,''


def track(addr, data, group, labels):
    x,y,z = struct.unpack_from('<iii',data,136)
    ref = number(data,552)
    ammo = number(data,596) if group else None
    return Track(labels[addr],group,number(data,108),x,y,z,labels.get(ref,'?' if ref else '-'),
                 ammo if ammo in (0,1) else None)


def full(frame, detail, failed=0):
    labels = names(detail)
    tracks = tuple(track(p,data,g,labels) for p,data,g in selected(detail,labels))
    return Scan(frame,detail.span,tracks,bool(failed or detail.errors-{SKIP_BURST}))


def locks(detail):
    """Resolve AA references once, including moving defenders and ships."""
    result = {p:[] for p in detail.aircraft}
    if result:
        for addr,name in detail.objects.items():
            if name.split('#')[0] in AA:
                data = detail.records.get((addr,1056)) or detail.records.get((addr,1456))
                if data and number(data,552) in result:
                    result[number(data,552)].append(name)
    return result


def needs_burst(detail):
    return (len(detail.aircraft)>1 or any(not number(p,1220) for p in detail.aircraft.values())
            or bool(detail.aircraft and any(size>1 for _,size in detail.flight_teams.values())))


def focus(detail):
    """Retain positions and target identities only, never pointers from a past sample."""
    points = tuple(struct.unpack_from('<ii',p,136) for p in detail.aircraft.values())
    targets = {detail.objects.get(number(p,552),'').partition('(')[0] for p in detail.aircraft.values()}
    return points,targets


def local_screen(detail, items, labels, previous_focus):
    """Keep the full frame intact. Limit only rereads of dense air defenses."""
    points,targets = focus(detail) if detail.aircraft else previous_focus
    keep = set()
    ranked = []
    for addr,data,group in items:
        if group or labels[addr] in targets:
            keep.add(addr)
        elif labels[addr].partition('#')[0] in AA:
            x,y = struct.unpack_from('<ii',data,136)
            distance = min(((x-a)**2+(y-b)**2 for a,b in points),default=float('inf'))
            locked = number(data,552) in detail.aircraft
            if locked or distance<=(16*256)**2:
                ranked.append((not locked,distance,addr))
    keep.update(addr for _,_,addr in sorted(ranked)[:max(0,MAX_OBJECTS-len(keep))])
    return [item for item in items if item[0] in keep]


def burst(detail, frame, frame_key, guards, *, limit=8, duration=.012, follow=False,
          previous_focus=((),())):
    """Refresh only the confirmed formation and its local screen. Never busy-wait.

    A stale or changed object ends the burst, without dropping the full frame.
    Do not copy a previous object's state across an unobserved disappearance.
    """
    if not follow and not needs_burst(detail):
        return
    read = detail.source
    labels = names(detail)
    items = list(selected(detail,labels))
    if len(items)>MAX_OBJECTS:
        items = local_screen(detail,items,labels,previous_focus)
    if not items:
        return
    if len(items)>MAX_OBJECTS:
        detail.errors.add(SKIP_BURST)
        return
    last = frame+detail.span
    until = time.monotonic()+duration
    batch = []
    for _ in range(limit):
        if time.monotonic()>=until:
            break
        time.sleep(.001)
        start = number(read(frame_key,4))
        if start<last or any(read(p,4)!=detail.records[p,4] for p in guards):
            break
        if start==last:
            continue
        tracks = []
        for addr,base,group in items:
            data = read(addr,len(base))
            offsets = (0,16,436)
            if group==PLAYER_FLIGHT:
                if not airborne(data):
                    break
                offsets += (1220,1452)
            elif group:
                offsets += (1220,1224) if len(base)==1228 else (1220,)
            if any(number(data,i)!=number(base,i) for i in offsets):
                break
            tracks.append(track(addr,data,group,labels))
        end = number(read(frame_key,4))
        if len(tracks)!=len(items) or end<start or any(read(p,4)!=detail.records[p,4] for p in guards):
            break
        batch.append((start,end-start,tracks))
        last = end
    if batch:
        packed = json.dumps(batch,separators=(',',':')).encode('ascii')
        if len(packed)>65536:
            raise ValueError('加采记录过长')
        detail.records[BURST,len(packed)] = packed
        if detail.aircraft:
            return last  # Last verified aircraft sample, including its read span.


def scans(row, detail):
    """Merge the primary sample and its optional flight-only subframes."""
    primary = full(row.frame,detail,row.failed)
    yield primary
    last = row.frame+row.span
    for (addr,_),data in row.records.items():
        if addr!=BURST:
            continue
        try:
            for start,span,raw in json.loads(data):
                if not isinstance(start,int) or not isinstance(span,int) or start<=last or span<0:
                    raise ValueError('空袭加采帧序异常')
                if not isinstance(raw,list) or not 0<len(raw)<=MAX_OBJECTS:
                    raise ValueError('空袭加采对象数量异常')
                tracks = tuple(Track(*obj) for obj in raw)
                for t in tracks:
                    if (not all(isinstance(s,str) for s in (t.name,t.group,t.target)) or
                            t.ammo_hint not in (None,0,1) or
                            not all(isinstance(n,int) for n in (t.hp,t.x,t.y,t.height))):
                        raise ValueError('空袭加采字段异常')
                expected = primary.tracks
                if len(expected)>MAX_OBJECTS:
                    # Dense screens always keep all aircraft and their identified targets.
                    present = {t.name for t in tracks}
                    present.update(t.target for t in expected if t.group)
                    expected = [t for t in expected if t.group or t.name in present]
                if [(t.name,t.group) for t in tracks] != [(t.name,t.group) for t in expected]:
                    raise ValueError('空袭加采成员与常规样本不符')
                yield Scan(start,span,tracks,primary.partial)
                last = start+span
        except (TypeError,UnicodeError,json.JSONDecodeError) as exc:
            raise ValueError('空袭加采格式损坏') from exc
