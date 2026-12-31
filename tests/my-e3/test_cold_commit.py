"""Lost worker at the durable-write boundary, and concurrent export."""
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from threading import Event
import test_projects
from test_integrated import p0,blocks
from engine import storage as st,panel,panel_project,panel_jobs,panel_view
from engine.common import digest


class Commit(test_projects.LocalCase):
    def setUp(self):
        super().setUp()
        self.name='Pilot'
        panel.register(self.name,**p0())
        panel_project.compose(self.name,1,'modules',panel.state(self.name)[-1],blocks(),settings={'workers':1})

    def test_interruption_yields_a_recoverable_address(self):
        pending=panel_jobs.incoming(self.name)
        with patch.object(panel,'confirm_cold_read',side_effect=RuntimeError('test interruption')):
            with self.assertRaises(RuntimeError):panel_jobs.execute(pending)
        with st.opened(self.name) as db:
            failed=st.status(db,pending['token'])
            self.assertEqual(failed['state'],'error')
            self.assertIsNone(failed['build'])
            self.assertFalse(failed['progress']['cold_read'])
            n=failed['progress']['saved_build']
            self.assertIs(st.cold_status(db,n,2),False)
        from engine.activity import cursor
        q=cursor(self.name)
        self.assertEqual((q['state'],q['verified'],q['next'],q['cold_read']),('readback_pending',False,'status',False))
        b=panel_view.resolve(self.name)
        with st.snapshot(self.name):
            self.assertFalse(panel_view.context(self.name,b)['current'])
        restored=panel_jobs.execute(panel_jobs.incoming(self.name))
        self.assertEqual(restored['build'],n)
        self.assertTrue(restored['cold_read'])
        q=cursor(self.name,known_fingerprint=q['fingerprint'])
        self.assertEqual((q['state'],q['verified'],q['next'],q['cold_read']),('candidate',False,'read_changed_stages',True))
        with st.opened(self.name) as db:
            self.assertIs(st.cold_status(db,n,2),True)
            self.assertEqual(db.execute('SELECT count(*) FROM build').fetchone()[0],1)

    def test_writer_allowed_during_compression(self):
        ready=Event();done=Event()
        result=panel.compile_project(self.name)
        initial=panel_view.pack
        def export():
            with st.snapshot(self.name):
                return panel_view.view(self.name,panel_view.resolve(self.name),'off')
        def pack(obj):
            ready.set()
            self.assertTrue(done.wait(8))
            return initial(obj)
        def advance():
            self.assertTrue(ready.wait(8))
            with st.opened(self.name,True) as db:
                db.execute('PRAGMA busy_timeout=400')
                token=st.start(db,2,dict(phase='test'))
                st.update(db,token,dict(phase='test_finished'),'complete',result['build'])
            done.set()
        with patch.object(panel_view,'pack',side_effect=pack):
            with ThreadPoolExecutor(2) as w:
                result_future=w.submit(export)
                w.submit(advance).result(timeout=10)
                self.assertEqual(result_future.result(timeout=10)['identity'],result['identity'])

    def test_second_read_cannot_mix_snapshots(self):
        with st.snapshot(self.name):
            with st.opened(self.name) as db:self.assertEqual(st.latest(db),2)
            st.release_read(self.name)
            with self.assertRaises(ValueError):
                with st.opened(self.name):pass
            with self.assertRaises(ValueError):
                with st.opened(self.name,True):pass

    def test_cold_validation_is_not_skipped_on_reuse(self):
        n=panel.compile_project(self.name)['build']
        with st.opened(self.name,True) as db:
            key,stage=db.execute('SELECT key,stage FROM dependency WHERE build=? AND stage=?',(n,'timing_couplings')).fetchone()
            encoded=st._encode(['not the original data'])
            db.execute('UPDATE memo SET value=?,checksum=? WHERE key=?',(encoded,digest([key,stage,encoded]),key))
        with self.assertRaisesRegex(ValueError,'Изменён результат этапа'):
            panel.compile_project(self.name)
