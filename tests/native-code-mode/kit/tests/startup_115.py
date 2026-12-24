"""Cold-process control. All permutations of the same three requests.
Use a trusted 1.0.14 kit and a disposable 'install.py agent' profile without accounts.
No system cache flush, providers, installer calls or remote model requests.
"""
import hashlib
import itertools
import json
import os
from pathlib import Path
import sys
import time
sys.dont_write_bytecode = True
from session_client import Client, BASE, digest, read

def measure(previous, home, workspace, output, cycles=6):
    assert __debug__ and cycles > 0
    assert not (home / 'auth.json').exists() and not output.exists()
    assert read(home / 'native-agent-profile.json') == {'policy':'workspace-read-v1'}
    directions = list(itertools.permutations(('old', 'ui', 'compute')))
    versions = {}
    for kit, route in [(previous,'old'),(BASE,'ui')]:
        h = digest(kit / 'inventory.json')
        assert h == ('d4acc17ed7606484cafe4d90b3bbb3de7f8ca590b69fb5dac69fecb2d2e8157c' if route == 'old'
                     else '9bdc12540d053710d20938225a5a935a5ee6656f71018e231ec12c2fdf83f6ab')
        files = read(kit / 'inventory.json')
        assert all(digest(kit / key) == value for key, value in files.items())
        versions[route] = h
    proof = {'previous':versions['old'], 'inventory':versions['ui'], 'cycles':cycles,
             'script':digest(Path(__file__)), 'client':digest(BASE / 'tests/session_client.py'),
             'model':None, 'rows':[], 'complete':False}
    original = os.environ.get('NATIVE_HEADLESS')
    def write():
        partial = output.with_suffix('.partial')
        with partial.open('x', encoding='utf8') as f:
            json.dump(proof, f, ensure_ascii=False, separators=(',', ':'))
        partial.replace(output)
    def run(route, position, block):
        os.environ['NATIVE_HEADLESS'] = '1' if route=='compute' else '0'
        entry = (previous if route=='old' else BASE) / 'plugins/native-code-mode/agent.mjs'
        start = time.perf_counter_ns()
        with Client(home, workspace, entry) as c:
            ready = time.perf_counter_ns()
            answer = c.run('python', 'print(6*7)', session_id='coldcheck')
            end = time.perf_counter_ns()
            s = answer['structuredContent']
            assert not answer.get('isError') and s['state']=='completed' and s['exit_code']==0
            assert s['stdout']['text'].strip()=='42' and len(c.tools)==16
            meta = answer['_meta']
            assert ('native-execution/failure-watch' in meta) == (route!='compute')
            timing = meta['native-execution/session-timing']
            assert timing['dispatch']=='dispatched'
            assert c.server['version'].endswith('native-b2e04a352cfb5451' if route=='old' else 'native-89877e007d2e5013')
            return {'route':route, 'block':block, 'order':position,
                    'start_ms':(ready-start)/1e6,'call_ms':(end-ready)/1e6,'total_ms':(end-start)/1e6,
                    'after_dispatch_ms':timing['after_dispatch_ms'],'queued_ms':timing['queued_ms'],
                    'admission_ms':timing.get('admission_ms'),'ok':True}
    try:
        for block, order in enumerate(directions * cycles):
            for position, route in enumerate(order):
                try:
                    proof['rows'].append(run(route,position,block))
                except BaseException as exc:
                    proof['rows'].append({'block':block,'route':route,'order':position,'error':type(exc).__name__,'ok':False})
                    write()
                    raise
            write()
        proof['complete'] = True
        write()
    finally:
        if original is None:
            os.environ.pop('NATIVE_HEADLESS',None)
        else:
            os.environ['NATIVE_HEADLESS'] = original
    from statistics import median
    from math import ceil
    for route in directions[0]:
        totals=sorted(row['total_ms'] for row in proof['rows'] if row['route']==route)
        print(route,len(totals),round(median(totals),2),round(totals[ceil(len(totals)*.90)-1],2))

if __name__=='__main__':
    measure(*(Path(arg).resolve() for arg in sys.argv[1:5]),cycles=int(sys.argv[5]) if len(sys.argv)>5 else 6)
