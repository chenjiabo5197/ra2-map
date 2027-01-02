"""Regressions for published campaign maps and the compatibility commands."""
from dataclasses import replace
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from missions.core import generate
from missions.pipeline import PLAYTEST_ENTRY, verify, verify_published
from missions.probe import candidates, trial
from missions.registry import lookup, variants
from ra2map import maplib
from ra2map.placement import factory_exit


class ExportTest(unittest.TestCase):
    def test_existing_factory_exits_are_not_building_sites(self):
        for number,u,v in ((1,43,50),(2,44,48)):
            cls = lookup(number).cls
            with self.subTest(mission=number):
                mission = cls()
                mission.layout()
                site = ('NAFLAK',u,v)
                self.assertNotIn(site, candidates(mission,*site))
                with self.assertRaisesRegex(ValueError,'blocked factory route at NAWEAP'):
                    trial(cls,[site])
                new_site = next(candidates(mission,'NAWEAP',u,v,radius=16))
                x,y,_,_ = mission.foundation(*new_site)
                mission.trees[factory_exit(x,y)] = 'TREE01'
                self.assertNotIn(new_site,candidates(mission,*new_site,radius=0))

    def test_damaged_settings_and_wave_rejected_for_every_variant(self):
        with TemporaryDirectory() as folder:
            for spec in variants():
                path = Path(folder) / spec.filename
                mission = generate(path, spec.cls)
                original = path.read_bytes()
                name = f'Name=all{spec.cls.number:02d}'.encode()
                changes = [
                    (name, b'Name=invalid', 'expected Name='),
                    (b'EndOfGame=yes', b'EndOfGame=no', 'expected EndOfGame='),
                    (b'HomeCell=98', b'OtherCell=98', 'expected HomeCell='),
                ]
                if spec.cls.waves:
                    # Change only Wave 1, even if another task force has the same first unit.
                    count,unit = spec.cls.waves[0][2][0]
                    force = next(key for _,key in maplib.entries(mission.sections['TaskForces'])
                                 if dict(maplib.entries(mission.sections[key]))['Name']=='Wave 1')
                    prefix = f'[{force}]\n0='
                    changes.append((f'{prefix}{count},{unit}\n'.encode(),
                                    f'{prefix}{count+1},{unit}\n'.encode(),
                                    'force or script mismatch .*Wave 1'))
                for source, replacement, message in changes:
                    with self.subTest(mission=spec.cls, source=source):
                        self.assertIn(source, original)
                        path.write_bytes(original.replace(source, replacement, 1))
                        with self.assertRaisesRegex(ValueError, message):
                            verify(path, spec.cls)

    def test_standalone_copy_is_required_and_checked_read_only(self):
        with TemporaryDirectory() as folder:
            spec = replace(lookup(2), out=Path(folder))
            path = spec.out / spec.filename
            generate(path, spec.cls)
            original = path.read_bytes()
            entry = spec.out / PLAYTEST_ENTRY
            with self.assertRaisesRegex(ValueError, 'missing playtest entry'):
                verify_published(spec)
            self.assertFalse(entry.exists())
            entry.parent.mkdir()
            entry.write_bytes(b'hand-edited')
            with self.assertRaisesRegex(ValueError, 'playtest map mismatch'):
                verify_published(spec)
            self.assertEqual(entry.read_bytes(), b'hand-edited')
            self.assertEqual(path.read_bytes(), original)
            entry.write_bytes(original)
            verify_published(spec)

    def test_legacy_commands_cannot_overwrite_on_help_verify_or_invalid_flags(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for pkg in ('ra2map', 'missions'):
                shutil.copytree(Path(__file__).resolve().parents[1] / pkg, root / pkg,
                                ignore=shutil.ignore_patterns('__pycache__'))
            for module, spec in (('snow_echo', lookup(1)), ('build_echo', lookup(1)),
                                 ('rich_start', lookup(1, 'rich-start')), ('build02', lookup(2))):
                path = root / '新关卡' / spec.out.name / spec.filename
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'hand-edited')
                for option, code in (('--help', 0), ('--verify', 2), ('--invalid', 2)):
                    with self.subTest(module=module, option=option):
                        result = subprocess.run(
                            [sys.executable, '-B', '-X', 'utf8', '-m', 'missions.'+module, option],
                            cwd=root, capture_output=True, env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'})
                        self.assertEqual(result.returncode, code, result.stderr)
                        if option == '--verify':
                            self.assertIn(b'incomplete map', result.stderr)
                        self.assertEqual(path.read_bytes(), b'hand-edited')
                        self.assertEqual(list(path.parent.iterdir()), [path])


if __name__ == '__main__':
    unittest.main()
