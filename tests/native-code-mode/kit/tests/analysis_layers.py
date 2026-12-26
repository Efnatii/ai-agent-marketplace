"""No network or working profiles. Test rollback and path ownership against the real layer installer."""
from pathlib import Path
import os,unittest,tempfile,sys
from unittest import mock
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base/'plugins/native-code-mode/packages/native/analysis'))
import layers as m

class Layers(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='native-layers-')
        self.addCleanup(self.tmp.cleanup)
        self.active=Path(self.tmp.name).resolve()/'live'
        self.stage=self.active.parent/'stage'
        self.mod='python/NativePacks/analysis-1234567890abcdef'
        self.pth='python/Lib/site-packages/native-analysis.pth'
        self.names=['node/node_modules','node/package.json','node/package-lock.json',self.pth,self.mod]
        for name in ['node/node_modules','python/Lib/site-packages']:
            (self.active/name).mkdir(parents=True)
        (self.active/'python/Lib/site-packages/prior.py').write_text('original')
        for name in self.names:
            f=self.stage/name
            if name in (self.mod,'node/node_modules'):f=f/'test.py'
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_text('../../NativePacks/analysis-1234567890abcdef\n' if name==self.pth else 'payload',encoding='ascii',newline='\n')
        self.node_inode=(self.active/'node/node_modules').stat().st_ino
    def after(self):
        self.assertEqual((self.active/'python/Lib/site-packages/prior.py').read_text(),'original')
        self.assertEqual((self.active/'node/node_modules').stat().st_ino,self.node_inode)
        self.assertTrue(all(not (self.active/p).exists()for p in self.names[1:]))
        self.assertFalse(any(self.active.rglob('.install.lock')))
        self.assertFalse((self.active/'.native-packs.lock').exists())
    def install(self,**kw):return m.activate(self.active,self.stage,self.names,**kw)
    def test_activation_withdrawal(self):
        data=self.install()
        self.assertEqual(data['phase'],'active')
        self.assertEqual(m.verify(self.active,data['id']),data)
        code=self.active/self.mod/'__pycache__'
        code.mkdir();(code/'test.cpython-312.pyc').write_bytes(b'cache')
        after=m.verify(self.active,data['id'],rollback=True)
        self.assertEqual(after['phase'],'withdrawn')
        self.after()
        self.assertEqual((m.receipt_path(self.active,data['id']).parent/'withdrawn'/self.mod/'test.py').read_text(),'payload')
        with self.assertRaises(ValueError):m.verify(self.active,data['id'],rollback=True)
    def test_failed_import_restores_everything(self):
        def fail():raise LookupError('import not found')
        with self.assertRaises(LookupError):self.install(check=fail)
        self.after()
        self.assertTrue(all((self.stage/p).exists()for p in self.names))
    def test_interruption_after_the_first_rename(self):
        default=m.put
        def fail(source,target):
            if target==self.active/self.mod:raise PermissionError('busy')
            default(source,target)
        with mock.patch.object(m,'put',fail):
            with self.assertRaises(PermissionError):self.install()
        self.after()
        self.assertTrue(all((self.stage/p).exists()for p in self.names))
    def test_other_package_manager_wins(self):
        first=self.active/'python/.install.lock'
        first.write_bytes(b'owner')
        with self.assertRaises(FileExistsError):self.install()
        self.assertEqual(first.read_bytes(),b'owner')
        first.unlink()
        self.after()
    def test_previously_installed_files(self):
        f=self.active/'node/node_modules/prior.js'
        f.write_text('prior')
        with self.assertRaises(ValueError):self.install()
        self.assertEqual(f.read_text(),'prior')
        self.after()
    def test_edited_package_is_kept(self):
        record=self.install()
        p=self.active/self.mod/'test.py'
        p.write_text('new')
        with self.assertRaises(ValueError):m.verify(self.active,record['id'],rollback=True)
        self.assertEqual(p.read_text(),'new')
        self.assertTrue((self.active/self.pth).exists())
    def test_unknown_path(self):
        for name in ['../other','python/NativePacks/stock','python/NativePacks/analysis-1234567890abcdef/./..','node/npm.cmd','powershell/Modules/CON','node/node_modules:other','C:/']:
            with self.assertRaises(ValueError):m.paths([name])
        with self.assertRaises(ValueError):m.paths(['powershell/Modules/abc','powershell/Modules/ABC'])
        with self.assertRaises(ValueError):m.receipt_path(self.active,'..')
    def test_dynamic_startup_is_rejected(self):
        for content in ['import os\n','../../NativePacks/stock\n','../../NativePacks/engineering-1234567890abcdef\n']:
            (self.stage/self.pth).write_text(content)
            with self.assertRaises(ValueError):self.install()
        self.after()
    def test_hard_links_are_not_adopted(self):
        (self.stage/self.mod/'linked.py').hardlink_to(self.active/'python/Lib/site-packages/prior.py')
        with self.assertRaises(ValueError):self.install()
        self.after()
    def test_rollback_with_busy_file_is_reversible(self):
        record=self.install()
        default=m.put
        def fail(source,target):
            if source==self.active/'node/package.json':raise PermissionError('busy')
            default(source,target)
        with mock.patch.object(m,'put',fail):
            with self.assertRaises(PermissionError):m.verify(self.active,record['id'],rollback=True)
        self.assertEqual(m.verify(self.active,record['id']),record)
if __name__=='__main__':
    result=unittest.TextTestRunner(stream=sys.stdout,verbosity=2 if '-v' in sys.argv else 1).run(unittest.defaultTestLoader.loadTestsFromTestCase(Layers))
    raise SystemExit(0 if result.wasSuccessful()else 1)
