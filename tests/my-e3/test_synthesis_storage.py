"""A cache can outgrow the 32-bit file limit while a ticket is running."""
import os,sqlite3,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'plugins/my-e3'))
from engine import common,storage


class History(unittest.TestCase):
    def test_age_is_not_a_single_record(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,MY_E3_HOME=tmp):
            p=common.pathof('History')
            with p.open('xb'):pass
            stat=Path.stat
            def declared_size(path,*args,**kwargs):
                s=stat(path,*args,**kwargs)
                if path==p:
                    values=list(s)
                    values[6]=2**31+4096
                    return os.stat_result(values)
                return s
            with patch.object(Path,'stat',declared_size):
                self.assertEqual(common.pathof('History'),p)
            cn=storage._open(p,True)
            try:
                self.assertLessEqual(cn.getlimit(sqlite3.SQLITE_LIMIT_LENGTH),128*1024*1024)
                self.assertEqual(cn.execute("pragma trusted_schema").fetchone()[0],0)
            finally:
                cn.close()
            try:os.link(p,p.with_name('Link.my_e3'))
            except OSError:return
            with self.assertRaises(ValueError):
                common.pathof('History')


if __name__=='__main__':unittest.main()
