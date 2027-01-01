"""Optional run metadata. The entry on disk may differ from a loaded save."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from ..maplib import entries, sections
from ..publication import read_manifest


def recorder_revision():
    """Resolve once when the watcher starts. Never require Git to record."""
    try:
        result = subprocess.run(['git','rev-parse','--verify','HEAD'],timeout=2,
                                cwd=Path(__file__).resolve().parents[2],
                                capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode==0:
            return result.stdout.decode('ascii').strip()
    except (OSError,subprocess.TimeoutExpired):
        pass
    return None


def identify_entry(game, filename, outputs):
    """Read one safe game entry and match its bytes to a published scenario."""
    if not re.fullmatch(r'[A-Za-z0-9_-]+\.map',filename,re.I):
        return None
    path = game/filename
    if not path.is_file() or path.is_symlink() or path.stat().st_size>16*1024*1024:
        return None
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    sec = sections(raw.decode('latin1'))
    counts = Counter()
    for _,row in entries(sec.get('Structures','')):
        fields = row.split(',')
        if len(fields)>1:
            counts[fields[1]] += 1
    entry = dict(filename=filename,sha256=digest,structures=dict(counts),
                 scenario=dict(entries(sec.get('Basic',''))).get('Name'))
    for manifest in sorted(outputs.glob('*/manifest.json')):
        try:
            info = read_manifest(manifest.parent)
        except (ValueError,OSError):
            continue
        if info['files'][info['filename']]==digest:
            entry.update({k:info.get(k) for k in ('mission','variant','case')})
            break
    return entry


def metadata_path(path):
    return Path(path).with_suffix('.meta.json')


def read_metadata(path):
    source = metadata_path(path)
    if not source.is_file():
        return {}
    try:
        info = json.loads(source.read_text(encoding='utf8'))
        if isinstance(info,dict) and info.get('schema')==1:
            return info
    except (OSError,ValueError):
        pass
    return {}


def begin_run(game, outputs, revision, snapshot):
    frame,_,mission,sides = snapshot
    meta = dict(schema=1,game_version='1.006',recorder_commit=revision,
                first_frame=frame,mission_filename=mission,
                observed_initial_credits={s.name:s.initial for s in sides if s.active},
                entry_is_evidence_of_loaded_save=False)
    if game is not None:
        meta['entry'] = identify_entry(game,mission,outputs)
    return meta


def save_metadata(csv_path, meta, rules):
    """Refresh only when new in-game definitions appear. Keep the last good copy."""
    target = metadata_path(csv_path)
    staging = target.with_suffix('.tmp')
    try:
        staging.write_text(json.dumps(dict(meta,observed_rules=rules),ensure_ascii=False,
                                      sort_keys=True,indent=2)+'\n',encoding='utf8')
        staging.replace(target)
    finally:
        staging.unlink(missing_ok=True)
