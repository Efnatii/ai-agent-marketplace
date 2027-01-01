"""Separate a missing background process from a slow calculation."""
import os
import sys
import subprocess
import unittest
from unittest.mock import patch
from pathlib import Path
from uuid import uuid4

import test_mcp
from engine import job_watch as job


class WorkerLifetime(unittest.TestCase):
    def test_fresh_record_wins_the_exit_race(self):
        key=uuid4().hex
        old=dict(state='running',token=key,progress={})
        self.assertEqual(job.observed(lambda:old)['worker'],'unconfirmed')
        rows=iter([old,dict(state='complete',token=key,build=11)])
        with patch.object(job,'live',return_value=False):
            self.assertEqual(job.observed(lambda:next(rows))['build'],11)
            self.assertEqual(job.observed(lambda:old)['state'],'interrupted')
        self.assertEqual(old['state'],'running')

    @unittest.skipUnless(os.name=='nt','Windows job handles')
    def test_token_lifetime_across_processes(self):
        key=uuid4().hex
        root=Path(job.__file__).parent.parent
        source=("import sys,json,os\n"
                "sys.path.insert(0,sys.argv[1])\n"
                "from engine.job_watch import watch,stamp\n"
                "with watch(sys.argv[2]):\n"
                " print(json.dumps(stamp(sys.argv[2],{},'running')),flush=True)\n"
                " sys.stdin.readline()\n"
                " os._exit(0)\n")
        import json
        with subprocess.Popen([sys.executable,'-B','-I','-c',source,str(root),key],
                 stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as worker:
            try:
                row=dict(state='running',token=key,progress=json.loads(worker.stdout.readline()))
                self.assertIs(job.live(row),True)
                self.assertEqual(job.observed(lambda:row)['worker'],'active')
                self.assertEqual(job.stamp(key,row['progress'],'complete'),{})
            finally:
                worker.stdin.close()
                worker.wait(timeout=12)
        self.assertEqual(job.observed(lambda:row)['state'],'interrupted')
        self.assertIsNone(job.live(dict(row,token='../invalid')))
        self.assertIsNone(job.live(dict(row,progress=dict(worker_session='another'))))
