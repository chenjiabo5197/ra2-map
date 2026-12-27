"""Compatibility entry point for the original Snow Echo trials."""
from missions.probe import SUPPORT, candidates, legacy_main, trial


def main():
    legacy_main(1)


if __name__=='__main__':
    main()
