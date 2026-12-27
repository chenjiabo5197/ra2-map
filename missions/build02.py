"""Compatibility entry point for Strait Blockade."""
from missions.build import legacy_main
from missions.pipeline import publish
from missions.registry import select


def build():
    return publish(select(mission=2))


if __name__ == '__main__':
    legacy_main(2)
