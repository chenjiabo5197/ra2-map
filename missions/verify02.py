"""Compatibility entry point for read-only Strait Blockade checks."""
from missions import pipeline
from missions.build import legacy_main
from missions.levels.strait_blockade import Mission02
from missions.registry import for_class
from missions.validators.common import require
from missions.validators.strait_blockade import verify_bases, verify_layout


def verify(path,cls=Mission02):
    require(for_class(cls).cls is Mission02,'wrong mission verifier')
    return pipeline.verify(path,cls)[0]


def checked_generate(path,cls=Mission02):
    return pipeline.checked_generate(path,cls)[0]


if __name__ == '__main__':
    legacy_main(2,verify_only=True)
