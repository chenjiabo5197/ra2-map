"""Local, replayable RA2 campaign samples. No pickle, game or Windows API needed to read."""
from dataclasses import dataclass
import json
import struct
import zlib

from .ra2process import IMAGE_HASH

HEADER = b'RA2TRACE\x01' + bytes.fromhex(IMAGE_HASH)
SAMPLE = struct.Struct('<qIIII')  # Unix microseconds, frame, span, failed reads, changes
ENTRY = struct.Struct('<II')      # game object address and read length (per run only)
MAX_BLOCK = 64 << 20


def xor_bytes(data, base):
    if base is None:
        return data
    return (int.from_bytes(data, 'little') ^ int.from_bytes(base, 'little')).to_bytes(len(data), 'little')


class Writer:
    """One independently compressed, length-delimited delta per accepted sample."""
    def __init__(self, file):
        self.file = file
        file.write(HEADER)
        self.previous = {}

    def append(self, micros, frame, span, failed, records, errors=()):
        if errors:
            # Address zero is never a valid game read. Reserve it for diagnostics
            # that cannot be reconstructed (e.g. a vector changed on re-check).
            encoded = json.dumps(sorted(errors), ensure_ascii=False).encode('utf-8')
            if len(encoded) > 65536:
                raise ValueError('扩展诊断过长')
            records = {**records, (0, len(encoded)): encoded}
        before = self.previous
        removed = before.keys() - records.keys()
        changed = [key for key, data in records.items() if before.get(key) != data]
        buf = bytearray(SAMPLE.pack(micros, frame, span, failed, len(changed)))
        for key in changed:
            buf.extend(ENTRY.pack(*key))
            buf.extend(xor_bytes(records[key], before.get(key)))
        for key in sorted(removed):
            buf.extend(ENTRY.pack(*key))
        if len(buf) > MAX_BLOCK:
            raise ValueError('单次记录过大')
        block = zlib.compress(buf, 2)
        self.file.write(struct.pack('<I', len(block)) + block)
        self.file.flush()
        self.previous = records


@dataclass
class Frame:
    micros: int
    frame: int
    span: int
    failed: int
    records: dict

    def warnings(self):
        for (address, _), data in self.records.items():
            if not address:
                messages = json.loads(data)
                if not isinstance(messages, list) or not all(isinstance(m, str) for m in messages):
                    raise ValueError('扩展诊断损坏')
                return set(messages)
        return set()

    def read(self, address, size):
        try:
            return self.records[address, size]
        except KeyError as exc:
            raise ValueError('此帧没有采集该字段') from exc


def frames(path):
    """Stream completed blocks, including while the recorder is running."""
    records = {}
    with path.open('rb') as f:
        if f.read(len(HEADER)) != HEADER:
            raise ValueError('记录版本或游戏版本不符')
        while True:
            size = f.read(4)
            if not size:
                break
            if len(size) != 4:
                raise ValueError('末尾记录长度不完整')
            length, = struct.unpack('<I', size)
            if not 0 < length <= MAX_BLOCK + (1 << 20):
                raise ValueError('压缩块大小异常')
            block = f.read(length)
            if len(block) != length:
                raise ValueError('末尾记录未写完')
            decoder = zlib.decompressobj()
            try:
                data = decoder.decompress(block, MAX_BLOCK + 1)
            except zlib.error as exc:
                raise ValueError('压缩块校验失败') from exc
            if not decoder.eof or decoder.unused_data or not SAMPLE.size <= len(data) <= MAX_BLOCK:
                raise ValueError('采样数据损坏')
            micros, frame, span, failed, n = SAMPLE.unpack_from(data)
            offset = SAMPLE.size
            records = records.copy()
            while offset < len(data):
                if offset + ENTRY.size > len(data):
                    raise ValueError('对象索引不完整')
                key = ENTRY.unpack_from(data, offset)
                offset += ENTRY.size
                size = key[1]
                if n:
                    if not 0 < size <= 65536 or offset + size > len(data):
                        raise ValueError('对象长度异常')
                    records[key] = xor_bytes(data[offset:offset+size], records.get(key))
                    offset += size
                    n -= 1
                elif records.pop(key, None) is None:
                    raise ValueError('移除的对象不存在')
            if n:
                raise ValueError('采样对象不完整')
            yield Frame(micros, frame, span, failed, records)
