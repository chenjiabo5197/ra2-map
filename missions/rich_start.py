"""Compatibility entry point for the rich-start variant of mission 01."""
from missions.build import legacy_main
from missions.levels.rich_start import OUT, RICH, RichStart
from missions.pipeline import publish, verify
from missions.registry import for_class


def read_back(path, cls=RichStart):
    return verify(path,cls)[0]


def build():
    return publish(for_class(RichStart))


if __name__ == '__main__':
    legacy_main(1,variant=RichStart.variant)
