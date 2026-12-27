"""Publish a validated set of local files while preserving unchanged outputs."""
from filecmp import cmp
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory


def publish_files(staged: Path, destination: Path):
    """Stage on the same disk. Roll back earlier replacements if a later one fails."""
    changes = []
    with TemporaryDirectory(dir=destination) as temp:
        for src in sorted(staged.rglob('*')):
            if not src.is_file():
                continue
            rel = src.relative_to(staged)
            dest = destination / rel
            if dest.is_symlink() or not dest.resolve().is_relative_to(destination.resolve()):
                raise ValueError(f'unsafe output path: {dest}')
            backup = None
            if dest.exists():
                if cmp(src, dest, shallow=False):
                    continue
                backup = Path(temp) / rel
                backup.parent.mkdir(exist_ok=True, parents=True)
                copy2(dest, backup)
            changes.append((src, dest, backup))

        replaced = []
        try:
            for src, dest, backup in changes:
                dest.parent.mkdir(exist_ok=True, parents=True)
                src.replace(dest)
                replaced.append((src, dest, backup))
        except OSError:
            for src, dest, backup in reversed(replaced):
                if backup is None:
                    dest.replace(src)
                else:
                    backup.replace(dest)
            raise
