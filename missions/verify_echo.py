"""Compatibility entry point for read-only South Bay checks."""
from missions.build import legacy_main
from missions.pipeline import checked_generate, verify as verify_export
from missions.registry import select
from missions.validators.common import groups


def verify(path, *, large=False):
    return verify_export(path,select(large=large).cls)


if __name__ == '__main__':
    legacy_main(1,verify_only=True)
