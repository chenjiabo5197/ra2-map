"""Compatibility entry point for the large South Bay map."""
from missions.build import legacy_main
from missions.pipeline import publish
from missions.registry import select


def build(*, large=False):
    return publish(select(large=large))


if __name__ == '__main__':
    legacy_main(1)
