from pathlib import Path
from hashlib import sha256
from contextlib import closing
from test_projects import LocalCase, st,pathof
from engine.portable import export


class Publication(LocalCase):
    def setUp(self):
        super().setUp()
        st.create('Example',dict(a=0))
        with st.opened('Example',True) as db:
            st.append(db,1,dict(a=1),'Switch')
            st.cache_put(db,'base','test',dict(signal=1))
            st.cache_put(db,'other','test',dict(signal=0))
            st.cache_put(db,'accel','pre.case',[1,2,3])
            for ver,key in [(1,'base'),(2,'other')]:
                st.store_build(db,ver,'demo',{'index':ver},{'P':{'passed':False}},dict(test=[key,False]))

    def test_branches_only_share_verified_prefix_in_one_snapshot(self):
        with st.opened('Example',True) as db:
            st.append(db,1,dict(a=2),'Other branch',branch=True)
            st.append(db,3,dict(a=3),'One more')
        with st.snapshot('Example') as db:
            seen=st.revision(db,4)
            seen['intent']['a']=100
            self.assertEqual(3,st.revision(db,4)['intent']['a'])
            self.assertEqual(1,st.revision(db,2)['intent']['a'])
            self.assertEqual(2,st.revision(db,3)['intent']['a'])
            self.assertEqual(3,st.revision(db,4)['intent']['a'])
        with st.opened('Example',True) as db:
            db.execute("UPDATE revision SET note='Changed' WHERE id=2")
        with st.snapshot('Example') as db:
            self.assertEqual(3,st.revision(db,4)['intent']['a'])
            with self.assertRaisesRegex(ValueError,'редакции 2'):st.revision(db,2)
        with st.opened('Example',True) as db:
            db.execute("UPDATE revision SET note='Changed again' WHERE id=1")
        with st.snapshot('Example') as db:
            with self.assertRaisesRegex(ValueError,'редакции 1'):st.revision(db,4)

    def test_all_builds_preserved_source_unchanged(self):
        initial=pathof('Example').read_bytes()
        receipt=export('Example',2,2)
        file=Path(receipt['path'])
        self.assertEqual(sha256(file.read_bytes()).hexdigest(),receipt['sha256'])
        self.assertEqual(receipt['cache_omitted'],1)
        self.assertEqual(initial,pathof('Example').read_bytes())
        self.assertFalse(receipt['manufacturing'])
        with closing(st._open(file,False))as db:
            for build in (1,2):
                result=st.build(db,build_id=build)
                self.assertFalse(result['proof']['P']['passed'])
                self.assertEqual(result['results']['test']['signal'],2-build)
            self.assertIsNone(st.cache_get(db,'accel'))

    def test_do_not_hide_damage_in_old_build(self):
        with st.opened('Example',True)as db:
            db.execute("UPDATE memo SET value='{}' WHERE key='base'")
        with self.assertRaises(ValueError):
            export('Example',2,2)
        self.assertFalse(list(pathof('Example').parent.glob('Snapshots/*/*.my_e3')))

    def test_unfinished_old_job_stays_unverified(self):
        with st.opened('Example',True) as db:
            key=st.start(db,1,dict(phase='reopen',saved_build=1))
        with closing(st._open(Path(export('Example',2,2)['path']),False))as db:
            self.assertEqual(db.execute('SELECT state FROM attempt WHERE token=?',(key,)).fetchone()[0],'detached')
            self.assertFalse(st.cold_status(db,1,1))
        with st.opened('Example',True) as db:
            self.assertEqual(db.execute('SELECT state FROM attempt WHERE token=?',(key,)).fetchone()[0],'running')
            st.start(db,2,dict(phase='running'))
        with self.assertRaises(ValueError):export('Example',2,2)

    def test_no_stale_review(self):
        with self.assertRaises(ValueError):
            export('Example',2,1)
