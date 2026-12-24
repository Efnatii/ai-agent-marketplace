"""Independent paired run using the public stdio client. No inference or credentials.
Pass a trusted previous kit, a disposable 'install.py agent' home, a test workspace and a new output file.
The primary case measures a median of eight warm cells in one Python session.
Sizes are UTF-8 bytes of the result object re-serialized without protocol framing.
"""
from pathlib import Path
from statistics import median
from time import perf_counter_ns as clock
import json
import os
import sys

sys.dont_write_bytecode = True
from session_client import BASE, Client, digest, pack, read

INVENTORIES = {
    '114': 'd4acc17ed7606484cafe4d90b3bbb3de7f8ca590b69fb5dac69fecb2d2e8157c',
    '115': '9bdc12540d053710d20938225a5a935a5ee6656f71018e231ec12c2fdf83f6ab'
}
ENGINES = {'114': 'native-b2e04a352cfb5451', '115': 'native-89877e007d2e5013'}


def source(k):
    return '\n'.join(['factor = '+str(k), 'rows = [']+
                     [f"    ('P{i:04d}', {i%28+1}, {i%11+5})," for i in range(150)]+
                     [']', 'print(factor * sum(q * price for name, q, price in rows))'])


def measure_one(kit, home, work, mode, route, block, order):
    os.environ['NATIVE_HEADLESS'] = '1' if mode=='compute' else '0'
    steps = []
    start = clock()
    with Client(home, work, kit/'plugins/native-code-mode/agent.mjs') as client:
        ready = clock()
        assert client.server['version'].endswith(ENGINES[route])
        assert len(client.tools) == 16

        def call(label, expected=None, **params):
            sent = clock()
            reply = client.call(title='Сверить сумму по данным', output_format='raw', **params)
            end = clock()
            assert not reply.get('isError'), label
            obj = reply['structuredContent']
            meta = reply.get('_meta', {})
            if expected is not None:
                assert obj.get('state') == 'completed' and obj['exit_code'] == 0
                assert obj['stdout']['text'].strip() == str(expected)
                assert meta['native-execution/session-timing']['dispatch'] == 'dispatched'
            steps.append({'case':label, 'ms':(end-sent)/1e6, 'bytes':len(pack(reply).encode())})
            return reply

        def cell(label, code, expected, **extra):
            return call(label, expected, language='python', session_id='burst', code=code, **extra)

        first = cell('cold', 'print(42)', 42)
        first_end = clock()
        if route=='115':
            assert ('native-execution/failure-watch' in first['_meta']) == (mode=='ui')
        for _ in range(8):
            cell('warm', 'print(42)', 42)
        subtotal = sum((i%28+1)*(i%11+5) for i in range(150))
        cell('code', source(1), subtotal, code_ref='ledger1')
        edit = call('edit', subtotal*2, edit={'ref':'ledger1', 'changes':[{'start':1,'text':'factor = 2'}]}, code_ref='ledger2')
        retry = call('rerun', subtotal*2, edit={'ref':'ledger2', 'action':'rerun'})
        for reply in (edit, retry):
            meta = reply['_meta']
            rev = meta['native-execution/revision']
            assert meta['native-execution/raw']['source'].startswith(chr(96)*3+'python\n'+source(2))
            if route=='115':
                assert rev['from_raw'] and rev['units']==len(source(2)) and 'code' not in rev
            else:
                assert rev['code']==source(2)
        assert call('show', edit={'action':'show','ref':'ledger2'})['structuredContent']['code']==source(2)
        assert len(steps)==13
        return dict(mode=mode,route=route,block=block,order=order,boot=(ready-start)/1e6,
                    first=(first_end-start)/1e6,warm=median(o['ms'] for o in steps[1:9]),
                    edit=steps[10]['bytes'],steps=steps,ok=True)


def run(old, home, work, dest, count=20):
    if not __debug__:
        raise RuntimeError('Use Python without -O')
    assert 1<=count<=100 and not dest.exists()
    assert old.is_dir() and work.is_dir() and not (home/'auth.json').exists()
    assert read(home/'native-agent-profile.json') == {'policy':'workspace-read-v1'}
    kits = {'114':old, '115':BASE}
    for key, root in kits.items():
        assert digest(root/'inventory.json') == INVENTORIES[key]
        assert all(digest(root/rel)==h for rel,h in read(root/'inventory.json').items())
    tmp = dest.with_name(dest.name+'.partial')
    assert not tmp.exists()
    receipt = dict(script=digest(Path(__file__)),client=digest(BASE/'tests/session_client.py'),
                   inventory=INVENTORIES,model=None,rows=[],count=count,complete=False)

    def checkpoint():
        with tmp.open('x', encoding='utf8') as f:
            json.dump(receipt,f,ensure_ascii=False,separators=(',',':'))
        tmp.replace(dest)

    prev = os.environ.get('NATIVE_HEADLESS')
    try:
        for block in range(count):
            for mode in (['ui','compute'] if block%4 in (0,3) else ['compute','ui']):
                for order, key in enumerate(['114','115'] if block%2==0 else ['115','114']):
                    try:
                        receipt['rows'].append(measure_one(kits[key],home,work,mode,key,block,order))
                    except BaseException as error:
                        receipt['rows'].append(dict(mode=mode,block=block,route=key,ok=False,error=type(error).__name__))
                        checkpoint()
                        raise
            checkpoint()
        receipt['complete']=True
        checkpoint()
    finally:
        if prev is None:
            os.environ.pop('NATIVE_HEADLESS',None)
        else:
            os.environ['NATIVE_HEADLESS']=prev
    for mode in ['ui','compute']:
        for key in kits:
            rows = [r for r in receipt['rows'] if r['mode']==mode and r['route']==key]
            print(mode,key,len(rows),'warm ms',round(median(r['warm'] for r in rows),3),
                  'edit bytes',median(r['edit'] for r in rows))

if __name__=='__main__':
    run(*(Path(p).resolve() for p in sys.argv[1:5]),count=int(sys.argv[5]) if len(sys.argv)>5 else 20)
