"""Пограничные случаи выборки restic и проверки библиотеки без рабочих данных."""
import importlib.util
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1] / 'settings'


def module(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Timeline(unittest.TestCase):
    def test_offset_fraction_and_date(self):
        t = module('snapshot_time')
        earlier = dict(time='2026-12-31T23:59:59.999999999Z', id='5' * 64)
        later = dict(time='2026-12-31T19:00:00-05:00', id='e' * 64)
        rows = [later, earlier]
        self.assertEqual(t.choose(rows, '2026-12-31'), earlier)
        self.assertEqual(t.choose(rows, '2027-01-01T02:59:59.999999999+03:00'), earlier)
        self.assertEqual(t.choose(rows, 'latest'), later)
        self.assertEqual(t.choose(rows, '2027-01-01T00:00:00Z'), later)
        self.assertEqual(t.choose(rows, '55555555'), earlier)
        self.assertGreater(t.moment('2027-01-01T00:00:00.1234568Z'), t.moment('2027-01-01T00:00:00.1234567Z'))

    def test_no_guess(self):
        choose = module('snapshot_time').choose
        rows = [dict(time='2027-01-01T10:00:00Z', id='a' * 63 + c) for c in 'bd']
        for key in ('aaaaaaaa', '2026-02-29', '2026-12-31', '2027-01-01T13:00:00',
                    '2027-01-01T13:00:00-03:63', 'latest|abc', '11111111'):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    choose(rows, key)


@unittest.skipUnless(os.name == 'nt', 'Windows')
class Publication(unittest.TestCase):
    def test_legacy_one_time_and_tamper(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            with patch.dict(os.environ, {'ATLAS_' + k: str(root) for k in
                             ('RUNTIME', 'DESTINATION', 'WORK', 'BACKUP_KEY', 'BACKUP_MIRROR')}):
                mod = module('recovery')
            library = root / 'Библиотека'
            library.mkdir()
            db = sqlite3.connect(':memory:')
            self.addCleanup(db.close)
            db.execute('CREATE TABLE projections(key TEXT PRIMARY KEY,revision TEXT)')
            target = library / 'Памятка.md'
            target.write_bytes(b'abc')
            stamp = target.stat().st_mtime_ns
            self.assertEqual(mod.library_audit(db, root, {'projections'}, enroll=True, complete=True), 1)
            tables = {'projections', 'library_seal'}
            target.write_bytes(b'def')
            os.utime(target, ns=(stamp, stamp))
            with self.assertRaisesRegex(ValueError, 'Нарушена публикация'):
                mod.library_audit(db, root, tables, enroll=True, complete=False)
            target.write_bytes(b'abc')
            (library / 'Ещё.md').write_bytes(b'abc')
            with self.assertRaisesRegex(ValueError, 'незарегистрированная'):
                mod.library_audit(db, root, tables, enroll=True, complete=True)
            with self.assertRaises(ValueError):
                mod.regular(library, '../другая-папка.md')


if __name__ == '__main__':
    unittest.main()
