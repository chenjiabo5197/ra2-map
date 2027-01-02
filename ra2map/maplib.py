"""RA2 terrain (LZO1X) and overlay (chunked LCW) I/O. Preserve original INI bytes via Latin-1."""
import base64
import re
import struct
from pathlib import Path

import lzo

RECORD = struct.Struct('<HHiBBB')
TILE = RECORD.size
STRIDE = 512
FIELDS = ('x', 'y', 'index', 'sub', 'level', 'ice')


def sections(text):
    return dict(re.findall(r'^\[([^]\r\n]+)\][ \t]*\r?\n(.*?)(?=^\[|\Z)', text, re.M | re.S))


def entries(body):
    for line in body.splitlines():
        data = line.partition(';')[0].strip()
        if '=' in data:
            key, val = data.split('=', 1)
            yield key.strip(), val.strip()


def _split_blocks(blob):
    off = 0
    blocks = []
    while off < len(blob):
        if off + 4 > len(blob):
            raise ValueError('truncated pack header')
        n, size = struct.unpack_from('<HH', blob, off)
        off += 4
        if not n or not size or off + n > len(blob):
            raise ValueError('invalid packed block size')
        blocks.append((n, size, blob[off:off+n]))
        off += n
    return blocks


def chunks(body):
    lines = sorted((int(i), s) for i, s in entries(body))
    data = ''.join(s for _, s in lines)
    return _split_blocks(base64.b64decode(data + '=' * (-len(data) % 4), validate=True))


def read_map(path):
    text = Path(path).read_bytes().decode('latin1')
    return text, chunks(sections(text)['IsoMapPack5'])


def decompress(blocks):
    raw = bytearray()
    for n, size, data in blocks:
        part = lzo.decompress(data, False, size, algorithm='LZO1X')
        if len(data) != n or len(part) != size:
            raise ValueError('bad LZO block')
        raw.extend(part)
    return bytes(raw)


def parse_tiles(raw):
    if len(raw) % TILE == 4 and raw.endswith(bytes(4)):
        raw = raw[:-4]
    if len(raw) % TILE:
        raise ValueError('incomplete terrain record')
    return [dict(zip(FIELDS, row)) for row in RECORD.iter_unpack(raw)]


def serialize_tiles(tiles, pad=0):
    return b''.join(RECORD.pack(*(t[k] for k in FIELDS)) for t in tiles) + bytes(pad)


def compress(raw, chunk=8192):
    blocks = []
    for start in range(0, len(raw), chunk):
        part = raw[start:start+chunk]
        packed = lzo.compress(part, 1, False, algorithm='LZO1X')
        blocks.append((len(packed), len(part), packed))
    return blocks


def rebuild_iso(blocks):
    packed = b''.join(struct.pack('<HH', n, size) + data for n, size, data in blocks)
    data = base64.b64encode(packed).decode('ascii')
    return ''.join(f'{i//72+1}={data[i:i+72]}\n' for i in range(0, len(data), 72))


def write_map(path, text, blocks):
    iso = rebuild_iso(blocks)
    newline = '\r\n' if '\r\n' in text else '\n'
    iso = iso.replace('\n', newline)
    result, count = re.subn(r'(^\[IsoMapPack5\][ \t]*\r?\n).*?(?=^\[|\Z)',
                            lambda m: m[1] + iso + newline, text, count=1, flags=re.M | re.S)
    if not count:
        raise ValueError('no IsoMapPack5 section')
    Path(path).write_bytes(result.encode('latin1'))


def lcw_decode(data, size):
    """Format80. Back-references are allowed to overlap the current output."""
    out = bytearray()
    pos = 0

    def take(n):
        nonlocal pos
        pos += n
        if pos > len(data):
            raise ValueError('truncated LCW command')
        return data[pos-n:pos]

    def word():
        return int.from_bytes(take(2), 'little')

    while True:
        op = take(1)[0]
        if op == 128:
            if len(out) != size or pos != len(data):
                raise ValueError('invalid LCW length')
            return out
        if op < 128:
            count = (op >> 4) + 3
            src = len(out) - ((op & 15) * 256 + take(1)[0])
        elif op < 192:
            out.extend(take(op & 63))
            continue
        elif op == 254:
            count = word()
            out.extend(take(1) * count)
            continue
        else:
            count = word() if op == 255 else (op & 63) + 3
            src = word()
        if src < 0 or src >= len(out) or len(out) + count > size:
            raise ValueError('invalid LCW reference')
        for i in range(count):
            out.append(out[src + i])


def unpack_overlay(body):
    raw = bytearray()
    for _, size, data in chunks(body):
        raw.extend(lcw_decode(data, size))
    if len(raw) != STRIDE ** 2:
        raise ValueError(f'expected a 512 x 512 overlay, got {len(raw)} bytes')
    return raw


def pack_overlay(raw):
    """Emit only standard fill and literal commands in independent 8 KiB blocks."""
    if len(raw) != STRIDE ** 2:
        raise ValueError('expected a 512 x 512 overlay')
    blocks = []
    for start in range(0, len(raw), 8192):
        part = raw[start:start+8192]
        encoded = bytearray()
        i = 0
        while i < len(part):
            j = i + 1
            while j < len(part) and part[j] == part[i]:
                j += 1
            if j - i >= 4:
                encoded.extend(struct.pack('<BHB', 254, j-i, part[i]))
                i = j
            else:
                j = i+1
                while j < min(len(part), i+63) and part[j:j+4] != bytes([part[j]])*4:
                    j += 1
                encoded.append(128 + j-i)
                encoded.extend(part[i:j])
                i = j
        encoded.append(128)
        blocks.append((len(encoded), len(part), bytes(encoded)))
    return rebuild_iso(blocks)


def project(x, y, width):
    """Continuous coordinates. Keep the offset of the second interleaved row."""
    return (x-y+width-1)/2, (x+y-width-1)/2


def cell(code):
    y, x = divmod(int(code), 1000)
    return x, y


def code(xy):
    # Interleaved UV rows (e.g. 55.5, 93.5) still name whole map cells.
    x, y = xy
    if int(x)!=x or int(y)!=y:
        raise ValueError('expected a whole map cell')
    return int(y)*1000 + int(x)


def terrain_kind(index, theater='SNOW'):
    if index in (-1, 0, 65535):
        return 'snow' if theater == 'SNOW' else 'ground'
    if 29 <= index <= 48 or 384 <= index <= 393 or 468 <= index <= 471:
        return 'ramp'
    if 49 <= index <= 88 or 148 <= index <= 175:
        return 'cliff'
    if 89 <= index <= 130:
        return 'shore'
    if 131 <= index <= 147:
        return 'grass'
    if 176 <= index <= 276 or 293 <= index <= 313 or 430 <= index <= 433:
        return 'road'
    if 277 <= index <= 292:
        return 'bridge'
    if 314 <= index <= 327:
        return 'water'
    if theater == 'SNOW':
        if 696 <= index <= 712:
            return 'rock'
        if 713 <= index <= 729:
            return 'ice'
        if 734 <= index <= 764:
            return 'concrete'
        if 765 <= index <= 778:
            return 'road'
    return 'unknown'


class MapMetadata:
    """Read mission objects and INI sections without unpacking terrain or overlays."""
    def __init__(self, path):
        self.sec = sections(Path(path).read_bytes().decode('latin1'))
        props = dict(entries(self.sec['Map']))
        self.w, self.h = map(int, props['Size'].split(',')[2:])
        self.local = tuple(map(int, props.get('LocalSize', props['Size']).split(',')))
        self.theater = props['Theater'].upper()
        self.terrain = {cell(k): v for k, v in entries(self.sec.get('Terrain', ''))}
        self.wp = {int(k): cell(v) for k, v in entries(self.sec.get('Waypoints', ''))}
        self.objects = []
        for section in ('Structures', 'Units', 'Infantry', 'Aircraft'):
            for _, row in entries(self.sec.get(section, '')):
                f = row.split(',')
                self.objects.append((section, f[0], f[1], (int(f[3]), int(f[4])), f))


class Map(MapMetadata):
    def __init__(self, path):
        super().__init__(path)
        items = parse_tiles(decompress(chunks(self.sec['IsoMapPack5'])))
        self.tiles = {(t['x'], t['y']): t for t in items}
        if len(items) != len(self.tiles):
            raise ValueError('duplicate terrain coordinates')
        self.overlay = {}
        if self.sec.get('OverlayPack', '').strip():
            ids = unpack_overlay(self.sec['OverlayPack'])
            frames = unpack_overlay(self.sec['OverlayDataPack'])
            self.overlay = {(i % STRIDE, i // STRIDE): (v, frames[i])
                            for i, v in enumerate(ids) if v != 255}

    def kind(self, p):
        return terrain_kind(self.tiles[p]['index'], self.theater)

    def inside(self, p):
        u, v = project(*p, self.w)
        x, y, w, h = self.local
        return x <= u < x+w and y <= v < y+h
