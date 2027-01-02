"""Оффлайн на Windows. Нужен только Python 3.12. Всё состояние создаётся во временной папке."""
import hashlib
import importlib.util
import json
import os
import sqlite3
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1] / 'settings'


class TicketTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name)
        paths = {k: root / k for k in ('DESTINATION', 'WORK', 'SPOOL', 'RUNTIME')}
        for folder in paths.values():
            folder.mkdir()
        spec = importlib.util.spec_from_file_location('tickets', ROOT / 'tickets.py')
        self.mod = m = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, {'ATLAS_' + k: str(p) for k, p in paths.items()}):
            spec.loader.exec_module(m)
        m.CFG.update(maxFiles=4, maxBytes=32768, allowUrgent=True)
        for folder in (m.ARCHIVES, m.ORIGINALS, m.FILES / 'На проверку', m.VAULT / 'Библиотека'):
            folder.mkdir(parents=True, exist_ok=True)
        self.db = d = m.connect()
        self.addCleanup(d.close)
        d.executescript("""
            CREATE TABLE changes(request TEXT PRIMARY KEY);
            CREATE TABLE receipts(id INTEGER PRIMARY KEY,received TEXT,file TEXT,kind TEXT,ext TEXT,
                                  status TEXT,route TEXT,family TEXT,item TEXT);
        """)
        d.executescript((ROOT / 'tickets.sql').read_text('utf-8-sig'))

    def write(self, number, level='normal', *, payload=b'memo', label=None, extra=None, header=None):
        uid = f'{number:032x}'
        target = self.mod.INBOX / f'{level}__{uid}.ticket'
        label = label or f'метка__Фонд__Лист-{number}__копия.md'
        entry = dict(path='file-0001.dat', label=label, bytes=len(payload),
                     sha256=hashlib.sha256(payload).hexdigest())
        entry.update(extra or {})
        doc = dict(v=1, id=uid, priority=header or level, kind='intake', entries=[entry])
        with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr('ticket.json', json.dumps(doc))
            z.writestr('file-0001.dat', payload)
        return target

    def test_priority_and_batch(self):
        m, d = self.mod, self.db
        for i, level in enumerate(['background', 'normal', 'high', 'urgent', 'high']):
            self.assertTrue(m.consume(d, self.write(i, level)))
        with d:
            for n, (name,) in enumerate(d.execute('SELECT file FROM ticket_files ORDER BY file')):
                d.execute("INSERT INTO receipts VALUES(?,?,?,'метка','md','queued','text','Фонд',?)",
                          (n, name.split('__')[0], name, str(n)))
        with patch.object(m, 'capacity', return_value=3):
            for batch in ([3], [2, 4], [1], [0]):
                tasks = m.batch(d, set(), False)
                self.assertEqual([x['id'] for x in tasks], batch)
                with d:
                    d.executemany("UPDATE receipts SET status='indexed' WHERE id=?", [(i,) for i in batch])
                m.finish(d)
        self.assertEqual(d.execute("SELECT count(*) FROM tickets WHERE stage='done'").fetchone()[0], 5)
        m.verify_inventory()

    def test_invalid_and_disabled_priority(self):
        m, d = self.mod, self.db
        examples = [self.write(1, header='urgent'), self.write(2, label='../out'),
                    self.write(3, extra={'sha256':'0' * 64}), self.write(4, payload=b'X' * 32769),
                    self.write(5, extra={'path':'other.dat'}), self.write(6, 'urgent')]
        m.CFG['allowUrgent'] = False
        for file in examples:
            self.assertFalse(m.consume(d, file))
        self.assertFalse(list(m.ORIGINALS.iterdir()))
        self.assertFalse(list(m.ARCHIVES.iterdir()))
        self.assertEqual(d.execute("SELECT count(*) FROM ticket_errors").fetchone()[0], 6)
        self.assertEqual(len(list((m.FILES / 'На проверку').glob('*.ticket'))), 6)

    def test_replay_and_collision(self):
        m, d = self.mod, self.db
        first = self.write(7)
        copy = first.read_bytes()
        claimed = first.with_name('.claimed-' + first.name)
        first.rename(claimed)
        first.write_bytes(copy)
        os.utime(first, (1, 1))
        self.assertEqual(m.pending(), [claimed, first])
        self.assertTrue(m.consume(d, claimed))
        self.assertFalse(m.consume(d, first))
        self.assertFalse(m.consume(d, self.write(7, payload=b'changed')))
        self.assertEqual(len(list(m.ORIGINALS.iterdir())), 1)
        self.assertEqual(d.execute('SELECT count(*) FROM tickets').fetchone()[0], 1)
        history = [r[0] for r in d.execute('SELECT event FROM ticket_events ORDER BY id')]
        self.assertEqual(history, ['verified', 'queued', 'duplicate', 'collision'])
        m.report(d)
        data = json.loads((m.VAULT / 'Библиотека/Тикеты.json').read_bytes())
        self.assertEqual(data['items'][0]['stage'], 'queued')
        self.assertNotIn('memo', str(data))

    def test_recover_and_verify(self):
        m, d = self.mod, self.db
        path = self.write(3)
        saved = m.ARCHIVES / f'20261120T000000123456Z__normal__{3:032x}__{m.digest(path)}.ticket'
        path.rename(saved)
        with self.assertRaises(RuntimeError):
            m.verify_inventory()
        m.recover(d)
        m.recover(d)
        self.assertEqual(d.execute('SELECT count(*) FROM ticket_files').fetchone()[0], 1)
        self.assertEqual(next(m.ORIGINALS.iterdir()).read_bytes(), b'memo')
        m.verify_inventory()
        saved.chmod(stat.S_IREAD | stat.S_IWRITE)
        saved.write_bytes(b'corrupt')
        with self.assertRaises(RuntimeError):
            m.verify_inventory()

    def test_incomplete_delivery(self):
        m = self.mod
        (m.INBOX / '.1234.part').write_bytes(b'x')
        (m.INBOX / 'x.tmp').write_bytes(b'z')
        low = self.write(1, 'background')
        high = self.write(2, 'urgent')
        self.assertEqual(m.pending(), [high, low])
        self.assertEqual(m.pending(True), [high])

    def test_oversize_never_copied_to_storage(self):
        m, d = self.mod, self.db
        f = self.write(24, 'high')
        with f.open('r+b') as stream:
            stream.truncate(m.CFG['maxBytes'] + 2 * m.CHUNK + 1)
        digest = m.digest(f)
        with patch.object(m, 'copy_part', side_effect=AssertionError('лишнее копирование')):
            self.assertFalse(m.consume(d, f))
        held = list((m.INBOX / 'На проверку').glob('*.oversize'))
        self.assertEqual(len(held), 1)
        self.assertEqual(m.digest(held[0]), digest)
        self.assertEqual(list(m.ARCHIVES.iterdir()), [])
        self.assertEqual(d.execute('select reason from ticket_errors').fetchone()[0], 'size')

    def test_sealed_transport_is_separate(self):
        m, d = self.mod, self.db
        def deliver(number, payload, **fields):
            key = f'{number:032x}'
            file = m.INBOX / f'urgent__{key}.ticket'
            item = dict(path='sealed.age', bytes=len(payload), sha256=hashlib.sha256(payload).hexdigest(), **fields)
            manifest = dict(v=1, id=key, kind='sealed', priority='urgent', created='2027-01-01T11:00:00Z', entries=[item])
            with zipfile.ZipFile(file, 'x') as archive:
                archive.writestr('ticket.json', json.dumps(manifest))
                archive.writestr('sealed.age', payload)
            return m.consume(d, file)
        # Проверяется только договор транспорта. Криптографию проверяют живым запуском age.
        raw = b'age-encryption.org/v1\n-> ' + b'.' * 300
        self.assertFalse(deliver(41, raw, label='clear.md'))
        self.assertFalse(deliver(42, b'clear text' * 25))
        self.assertTrue(deliver(43, raw))
        self.assertTrue(deliver(44, raw))
        self.assertEqual(d.execute("SELECT count(*) FROM tickets WHERE kind='sealed' AND stage='done'").fetchone()[0], 2)
        self.assertFalse(d.execute("SELECT * FROM ticket_files").fetchone())
        self.assertEqual(len(list((m.FILES / 'Закрыто').glob('*.age'))), 1)
        self.assertFalse(list(m.ORIGINALS.iterdir()))
        m.verify_inventory()
        with self.assertRaises(sqlite3.IntegrityError):
            d.execute('DELETE FROM sealed_payloads')

    def test_publication_is_logged_once_for_completed_work(self):
        m, d = self.mod, self.db
        self.assertTrue(m.consume(d, self.write(52)))
        self.assertTrue(m.consume(d, self.write(53)))
        m.mark(d, f'{52:032x}', 'done')
        with patch.object(m, 'step', side_effect=RuntimeError('отмена')):
            with self.assertRaises(RuntimeError):
                m.publish(d)
        self.assertFalse(d.execute("SELECT * FROM ticket_events WHERE event='published'").fetchone())
        with patch.object(m, 'step'), patch.object(m, 'capacity', return_value=1):
            m.publish(d)
            m.publish(d)
        self.assertEqual([r[0] for r in d.execute("SELECT request FROM ticket_events WHERE event='published'")], [f'{52:032x}'])


    def test_reject_invalid_policy(self):
        self.mod.CFG['maxWorkers'] = 0
        with self.assertRaises(ValueError):
            self.mod.main('doctor')


if __name__ == '__main__':
    unittest.main(verbosity=2)
