"""Only touch data created in a fresh TemporaryDirectory. No real cache writes."""
from pathlib import Path
import os, sys, unittest
from unittest.mock import patch
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import same_version as prior
api=prior.api

class Review(unittest.TestCase):
    setUp=prior.RegisteredCache.setUp
    record=prior.RegisteredCache.record
    def test_path_guard(self):
        src=self.record('10',b'good','registered',True)
        api.check_member(self.home,src/'inventory.json')
        api.check_member(self.home,self.cache/'absent')
        for name in (self.home.parent/'outside',self.cache/'..'/'agent.mjs',self.cache/'name:stream'):
            with self.assertRaises(ValueError):
                api.check_member(self.home,name)
    def test_before(self):
        self.record('10',b'good','registered',True)
        test=self.cache/'server.mjs'
        test.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            with api.protect_other_releases(self.home):
                self.fail('a changed cache was accepted')
        test.rename(self.cache/'unlocked')
    def test_after(self):
        self.record('10',b'good','registered',True)
        test=self.cache/'server.mjs'
        with self.assertRaisesRegex(RuntimeError,'изменился'):
            with api.protect_other_releases(self.home):
                test.write_bytes(b'changed')
        test.rename(self.cache/'released')
    def test_partial_copy(self):
        src=self.record('10',b'good','registered',True,'agent.mjs')
        with api.protect_other_releases(self.home):
            self.assertFalse((self.cache/'agent.mjs').exists())
        self.assertEqual((self.cache/'server.mjs').read_bytes(),b'good')
        self.assertTrue((src/api.REL/'agent.mjs').is_file())
    def test_pin_before_first_read(self):
        self.record('10',b'good','registered',True)
        reads=[];pins=[]
        digest=api.digest;hold=api.pin_sources
        def guarded(p):
            if p.parent==self.cache:
                self.assertIn(p,pins)
                reads.append(p)
            return digest(p)
        def protect(stack,path):
            hold(stack,path)
            pins.append(path)
        with patch.object(api,'digest',guarded),patch.object(api,'pin_sources',protect):
            with api.protect_other_releases(self.home):
                self.assertEqual(len(reads),3)
                self.assertEqual(set(reads),set(pins))
                if os.name=='nt':
                    with self.assertRaises(PermissionError):
                        (self.cache/'server.mjs').rename(self.cache/'cannot-move')
        self.assertEqual(len(pins),3)
        for file in pins:self.assertEqual(reads.count(file),2)
        (self.cache/'server.mjs').rename(self.cache/'can-move')
    def test_source_mismatch(self):
        src=self.record('10',b'good','registered',True)
        (src/api.REL/'server.mjs').write_bytes(b'other')
        with self.assertRaises(ValueError):
            with api.protect_other_releases(self.home):
                self.fail('a modified original was accepted')
    def test_redirect(self):
        target=self.home/'original'
        target.mkdir()
        member=target/'file.txt';member.write_text('constant','utf-8')
        link=self.home/'alternate'
        if os.name=='nt':
            import _winapi
            _winapi.CreateJunction(str(target),str(link))
        else:
            link.symlink_to(target,target_is_directory=True)
        try:
            for path in (link,link/'file.txt',link/'absent'):
                with self.assertRaises(ValueError):
                    api.check_member(self.home,path)
        finally:
            if os.name=='nt':link.rmdir()
            else:link.unlink()
        self.assertEqual(member.read_text('utf-8'),'constant')

if __name__=='__main__':
    if not __debug__:raise SystemExit('Run without -O')
    unittest.main()
