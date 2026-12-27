"""Compatibility entry point for Snow Echo, the large South Bay mission."""
from missions.core import generate as generate_campaign
from missions.levels.grand_bay import GrandBay as Mission, OUT
from missions.settings import OUTPUT_ROOT

W, H, LOCAL = Mission.width, Mission.height, Mission.local


def generate(path, variant=Mission):
    return generate_campaign(path,variant)


if __name__ == '__main__':
    from missions.build import legacy_main
    legacy_main(1)
