"""Publish a validated set of local files while preserving unchanged outputs."""
from filecmp import cmp
from hashlib import sha256
import json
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


MANIFEST = 'manifest.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write_manifest(folder, mission, variant, filename, case=None):
    """Bind generated previews to the exact map in the same atomic publication."""
    files = {p.relative_to(folder).as_posix():digest(p) for p in sorted(folder.rglob('*'))
             if p.is_file() and p.suffix.lower() in ('.map','.png')}
    info = dict(schema=1,mission=mission,variant=variant,case=case,filename=filename,files=files)
    (folder/MANIFEST).write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n',
                                 encoding='utf8',newline='\n')


def read_manifest(folder):
    info = json.loads((folder/MANIFEST).read_text(encoding='utf8'))
    if (not isinstance(info,dict) or info.get('schema')!=1
            or not isinstance(info.get('files'),dict)
            or not isinstance(info.get('filename'),str)
            or info['filename'] not in info['files']
            or not all(isinstance(value,str) and len(value)==64 for value in info['files'].values())):
        raise ValueError('invalid publication manifest')
    return info


def verify_manifest(folder, mission, variant, filename, case=None):
    # Older exports and the read-only verification of a single .map stay valid.
    if not (folder/MANIFEST).exists():
        return
    info = read_manifest(folder)
    if (info.get('mission'),info.get('variant'),info['filename'],info.get('case')) != (
            mission,variant,filename,case):
        raise ValueError('publication variant mismatch')
    if (not {'preview.png','地形与资源.png','完整地图.png'} <= info['files'].keys()
            or not {'作战简报.png','作战说明.png'}.intersection(info['files'])):
        raise ValueError('incomplete preview manifest')
    for rel,expected in info['files'].items():
        path = folder/rel
        if (not path.resolve().is_relative_to(folder.resolve()) or not path.is_file()
                or digest(path)!=expected):
            raise ValueError(f'published file missing or changed: {rel}')
