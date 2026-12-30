"""Run a real stdio MCP server. Never open a desktop, use an agent or call a network."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from test_projects import LocalCase, PLUGIN, e
from engine import VERSION, PLUGIN_VERSION


class Protocol(LocalCase):
    def setUp(self):
        super().setUp()
        self.io=ThreadPoolExecutor(max_workers=1)
        self.child=subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(PLUGIN/'server.py')],
            cwd=self.dir.name,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
            encoding='utf8',env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'),
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.n=0
        self.name='Система 24 В'

    def tearDown(self):
        try:
            self.child.stdin.close()
            try:
                self.child.wait(timeout=60)
            except subprocess.TimeoutExpired:
                self.child.terminate()
                self.child.wait(timeout=5)
                raise
            err=self.child.stderr.read()
            self.child.stdout.close()
            self.child.stderr.close()
            self.assertEqual(self.child.returncode,0,err[-2000:])
            self.assertNotIn('Traceback',err)
        finally:
            self.io.shutdown(wait=True)
            super().tearDown()

    def rpc(self,method,params=None):
        self.n+=1
        q=dict(jsonrpc='2.0',method=method,id=self.n,params=params or {})
        self.child.stdin.write(json.dumps(q,ensure_ascii=False)+'\n')
        self.child.stdin.flush()
        line=self.io.submit(self.child.stdout.readline).result(timeout=90)
        self.assertTrue(line,'Unexpected end of JSON-RPC stream')
        r=json.loads(line)
        self.assertEqual(r['id'],self.n)
        return r['result']

    def tool(self,cmd,err=False,**args):
        res=self.rpc('tools/call',dict(name='my_e3_'+cmd,arguments=args))
        body=res['content'][0]['text']
        self.assertEqual(res['isError'],err,body[:300])
        return body if err else json.loads(body)

    def project(self,cmd,**args):
        return self.tool(cmd,name=self.name,**args)

    def setup_check(self):
        res=self.rpc('initialize',{'protocolVersion':'2025-06-18'})
        manifest=json.loads((PLUGIN/'.codex-plugin'/'plugin.json').read_text(encoding='utf-8'))
        self.assertEqual(PLUGIN_VERSION,manifest['version'])
        self.assertEqual(res['serverInfo']['version'],PLUGIN_VERSION)
        self.child.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        self.child.stdin.flush()
        tools={t['name']:t for t in self.rpc('tools/list')['tools']}
        self.assertNotIn('my_e3_owner-review',tools)
        for label in ('my_e3_network','my_e3_verify','my_e3_system','my_e3_evidence',
                      'my_e3_progress','my_e3_experiment'):
            self.assertTrue(tools[label]['annotations']['readOnlyHint'])
        for label in ('my_e3_create','my_e3_start','my_e3_propose'):
            self.assertFalse(tools[label]['annotations']['readOnlyHint'])
        doctor=self.tool('doctor')
        self.assertTrue(doctor['ready'])
        self.assertEqual(doctor['version'],PLUGIN_VERSION)
        self.assertEqual(doctor['engine_version'],VERSION)

    def test_mcp_guardrails_and_reoptimize(self):
        self.setup_check()
        self.project('create',case='two')
        for extra in (dict(contacts=[]),dict(network={}),dict(graph={}),dict(settings={'sql':'ignored'})):
            self.project('propose',err=True,parent=1,note='Не разрешается',**extra)
        self.project('owner-review',err=True,parent=1,note='Нет такой операции')
        self.project('network',err=True,variant='X')
        self.tool('create',err=True,name='../escape',case='two')
        self.assertEqual(self.project('inspect')['revision'],1)
        r=self.project('compile')
        self.assertEqual(r['status'],'passed')
        a=self.project('network',build_id=1)
        self.assertEqual(a['resources']['housings'],1)
        self.assertFalse(a['manufacturing'])
        b=self.project('optimize',parent=1,note='Меньше места',settings={'objectives':['width']})
        self.assertEqual(b['run']['status'],'passed')
        self.assertLess(self.project('network')['resources']['width'],a['resources']['width'])
        self.assertTrue(self.project('compare',left=1,right=2))
        v=self.project('verify')
        self.assertTrue(v['verified'])
        self.project('transition',start=0,end=0,err=True)
        self.assertTrue(self.project('transition',start=0,end=1)['matches'])

    def test_background_finishes_without_any_more_messages(self):
        """Reading the database must suffice. No ping or status may unblock a DLL load."""
        import sqlite3
        self.setup_check()
        created=self.project('create',case='two')
        ticket=self.project('start')
        cutoff=time.monotonic()+45
        uri=Path(created['path']).as_uri()+'?mode=ro'
        while True:
            with sqlite3.connect(uri,uri=True,timeout=4) as db:
                db.execute('PRAGMA query_only=ON')
                state,idx=db.execute('SELECT state,build FROM attempt WHERE token=?',
                                     (ticket['token'],)).fetchone()
            db.close()
            if state!='running' or time.monotonic()>=cutoff:
                break
            time.sleep(.25)
        self.assertEqual((state,idx),('complete',1))
        answer=self.project('status',token=ticket['token'])
        self.assertEqual(answer['outcome']['status'],'passed')
        self.assertTrue(self.project('verify',build_id=idx)['verified'])
        # The private worker must refuse to reclaim a completed calculation.
        data={k:ticket[k] for k in ('name','token','fingerprint')}
        again=subprocess.run([sys.executable,'-I','-B','-X','utf8',str(PLUGIN/'server.py'),
                              '--inside','--background'],input=json.dumps(data).encode(),
                             capture_output=True,timeout=20,cwd=self.dir.name,
                             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.assertNotEqual(again.returncode,0)
        self.assertEqual(self.project('inspect',section='builds')['total'],1)

    def test_background_search_and_timed_replay(self):
        self.setup_check()
        self.project('create',case='system')
        ticket=self.project('start')
        token=ticket['token']
        self.project('start',err=True)
        deadline=time.monotonic()+120
        observed=set()
        partial=None
        while time.monotonic()<deadline:
            state=self.project('status',token=token)
            observed.add(state['phase'])
            if state['state']!='running':
                break
            if partial is None and state['choices']:
                partial=self.project('report',token=token)
                self.assertTrue(Path(partial['path']).is_file())
                self.assertEqual(self.project('tree',token=token)['revision'],1)
                if partial['partial']:
                    self.assertFalse(partial['current'])
                    self.assertIsNone(partial['build'])
            time.sleep(.18)
        self.assertEqual(state['state'],'complete',state)
        self.assertTrue(observed)
        self.assertEqual(state['outcome']['status'],'passed')
        c=self.project('tree',scope='selected')['items'][0]
        self.assertEqual(c['summary']['transfers'],4032)
        outcome=self.project('progress')
        self.assertEqual(len(outcome['passed']),5)
        self.assertEqual(outcome['links'],outcome['connected'])
        cap=self.project('progress',section='feasibility')['gate']
        self.assertEqual(cap['timer_windows']['RUN']['count'],15)
        self.assertTrue(self.project('system',mode='separation')['complete'])
        self.assertTrue(self.project('progress',section='unit',output='RUN')['bench']['ok'])
        flow=self.project('system',mode='switching',limit=1)
        self.assertEqual(flow['total'],4096)
        self.assertTrue(flow['power']['ok'])
        self.assertTrue(self.project('system',mode='limits')['total'])
        self.project('experiment',start=0,end=63,err=True)
        self.project('experiment',start=0,end=63,hypothesis='Swap contact',contacts={},err=True)
        self.project('experiment',start=0,end=63,hypothesis='No effect',adjust={},err=True)
        self.assertEqual(self.project('tree',output='RUN')['total'],426)
        self.assertEqual(self.project('tree',output='RUN',scope='pass')['total'],15)
        t=self.project('timing',output='RUN',mode='tie')
        self.assertTrue(t['detail']['ok'])
        self.assertFalse(self.project('timing',output='RUN',key='run-0-162')['accepted'])
        self.assertTrue(self.project('transition',start=0,end=63)['matches'])
        self.assertEqual(self.project('system',mode='truth',limit=2)['total'],64)
        for mode in ['normal','gap','transfer','dc','starts','faults','diagnosis']:
            result=self.project('system',mode=mode,limit=2)
            self.assertEqual(result['variant'],c['id'])
        self.assertEqual(self.project('evidence',req_id='G.1')['result']['state'],'passed')
        report=self.project('report',token=token)
        self.assertFalse(report['partial'])
        self.assertEqual(report['variant'],c['id'])
        self.assertEqual(sha256(Path(report['path']).read_bytes()).hexdigest(),report['sha256'])
        self.assertTrue(self.project('verify')['verified'])
