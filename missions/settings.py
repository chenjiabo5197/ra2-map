"""Shared Allied campaign template and INI helpers."""
from pathlib import Path

TEMPLATE = Path(__file__).with_name('allied.ini')
OUTPUT_ROOT = TEMPLATE.parents[1] / '新关卡'
BLUE, RED, GRAY = 'Alliance', 'Russians', 'Neutral'

# The original writer prefixed both shipped maps with the same two comment lines.
# Preserve those bytes only on the legacy exports. New levels use Campaign.header.
LEGACY_HEADER = '; Snow Echo | Allied mission 01\n; Destroy three reactors and capture the Soviet battle lab.\n\n'


def lines(rows):
    return '\n'.join(f'{i}={v}' for i, v in enumerate(rows))


def kv(d):
    return '\n'.join(f'{k}={v}' for k, v in d.items())
