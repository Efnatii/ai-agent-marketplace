"""Rehearse a same-label rollback in an independent, tiny, disposable Codex home."""
import sys, tempfile, unittest
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import install as api

class RegisteredCache(unittest.TestCase):
    def setUp(self):
        ctx=tempfile.TemporaryDirectory(prefix='native-receipt-')
        self.addCleanup(ctx.cleanup)
        self.home=Path(ctx.name).resolve()
        self.cache=self.home/'plugins/cache/native-local/native-code-mode/1.0.11'
        self.cache.mkdir(parents=True)
        self.root=api.owner(self.home)
    def record(self,tag,data,stage,copy=False,skip=None):
        body={'server.mjs':data,'agent.mjs':b'agent','plugin.json':b'{"version":"1.0.11"}'}
        entries={api.REL+'/'+name:value for name,value in body.items()}
        entries['.agents/plugins/marketplace.json']=b'{}'
        manifest={f:api.hash_bytes(v)for f,v in entries.items()}
        encoded=api.encode(manifest)
        key=api.hash_bytes(encoded)
        source=self.root/'sources'/key[:20]
        for rel,value in entries.items():
            p=source/rel
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(value)
        (source/'inventory.json').write_bytes(encoded)
        status=dict(version='1.0.11',installed=str(self.cache),sourceHash=key,entryHash=api.hash_bytes(data))
        tx=self.root/'transactions'/tag
        tx.mkdir(parents=True)
        (tx/'transaction.json').write_bytes(api.encode(dict(stage=stage,status=status,source=str(source))))
        if copy:
            for name,value in body.items():
                if skip!=name:(self.cache/name).write_bytes(value)
        return source
    def rows(self,*exclude):
        return list(api.registered_caches(self.home,excluded=exclude))
    def example(self,missing=None):
        self.record('10',b'rolled-back','rolled-back')
        self.record('30',b'oldest','rolled-back')
        return self.record('20',b'active','registered',True,missing)
    def test_active_complete(self):
        src=self.example()
        self.assertEqual(self.rows()[0][1],src)
        self.assertFalse(self.rows(src))
    def test_both_registered(self):
        self.example()
        self.record('40',b'other','registered')
        with self.assertRaises(ValueError):self.rows()
    def test_two_rollbacks_no_preference(self):
        self.record('10',b'old','rolled-back')
        self.record('20',b'new','rolled-back',True)
        with self.assertRaises(ValueError):self.rows()
    def test_incomplete_and_excluded(self):
        src=self.example('agent.mjs')
        for args in [(),(src,)]:
            with self.assertRaises(ValueError):self.rows(*args)
        self.assertFalse((self.cache/'agent.mjs').exists())
    def test_mix(self):
        self.example()
        (self.cache/'server.mjs').write_bytes(b'oldest')
        with self.assertRaises(ValueError):self.rows()
    def test_foreign_file(self):
        self.example()
        (self.cache/'unrelated').write_bytes(b'keep')
        with self.assertRaises(ValueError):self.rows()
        self.assertEqual((self.cache/'unrelated').read_bytes(),b'keep')
    def test_same_content_different_receipts(self):
        src=self.record('10',b'same','rolled-back',True)
        self.record('20',b'same','registered')
        self.assertEqual(self.rows()[0][1],src)
    def test_single_rollback_stays_protected(self):
        src=self.record('10',b'old','rolled-back',True)
        self.assertEqual(self.rows()[0][1],src)
    def test_unambiguous_partial_cache_repair_is_still_possible(self):
        src=self.record('10',b'old','registered',True,'agent.mjs')
        [(directory,source,manifest)]=self.rows()
        existing,missing=api.cache_contents(self.home,directory,source,manifest)
        self.assertIn(self.cache/'server.mjs',existing)
        self.assertEqual(list(missing),[self.cache/'agent.mjs'])
        self.assertEqual(source,src)
    def test_corrupt_source(self):
        src=self.example()
        (src/api.REL/'server.mjs').write_bytes(b'changed')
        with self.assertRaises(ValueError):self.rows()

if __name__=='__main__':unittest.main()
