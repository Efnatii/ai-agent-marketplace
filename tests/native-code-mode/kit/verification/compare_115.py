"""Пересчёт по исходным наблюдениям. Только стандартная библиотека, без запуска программ или обращения к модели."""
from pathlib import Path
import hashlib
import json
import math
import random
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[1]
OLD='d4acc17ed7606484cafe4d90b3bbb3de7f8ca590b69fb5dac69fecb2d2e8157c'
NEW='9bdc12540d053710d20938225a5a935a5ee6656f71018e231ec12c2fdf83f6ab'
ENGINE='native-89877e007d2e5013'

def read(name):
    return json.loads((ROOT/'evidence'/name).read_bytes())

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def stats(xs):
    assert xs and all(math.isfinite(t) and t>0 for t in xs)
    return dict(n=len(xs),median=round(median(xs),4),p90=round(sorted(xs)[math.ceil(.90*len(xs))-1],4))

def pair(rows,base,other,key,count=20):
    def by_order(label):
        picked=sorted((r for r in rows if r['route']==label),key=lambda r:r['block'])
        assert [r['block'] for r in picked]==list(range(count))
        return [r[key] for r in picked]
    old=by_order(base)
    new=by_order(other)
    changes=[100*(x-y)/x for x,y in zip(old,new,strict=True)]
    previous=stats(old)
    current=stats(new)
    # Sample pairs, not individual requests within a warm process.
    rng=random.Random(20261224)
    boot=sorted(median(rng.choices(changes,k=count)) for _ in range(10000))
    tail=100*current['p90']/previous['p90']-100
    return dict(base=previous,new=current,paired=round(median(changes),4),
                wins=sum(x>0 for x in changes),low=round(boot[249],3),high=round(boot[9749],3),
                p90Change=round(tail,3),speed=median(changes)>=15 and boot[249]>0 and tail<=10)

def paired_native(rows,public=False):
    assert len(rows)==80
    for row in rows:
        assert row['ok'] and row['mode'] in ('ui','compute') and row['route'] in ('114','115')
        assert row['order']==(row['route']=='115')^(row['block']%2)
        traces=row['steps' if public else 'traces']
        assert [r['case'] for r in traces]==['cold']+['warm']*8+['code','edit','rerun']+(['show'] if public else [])
        assert row['warm']==median(r['ms'] for r in traces[1:9])
        assert row['edit']==traces[10]['bytes' if public else 'wire']
        if not public:
            assert row['calls']==13 and row['schema']==(30557 if row['route']=='114' else 27917)
            assert row['rerun']==traces[11]['wire']
    result={}
    for mode in ('ui','compute'):
        sample=[r for r in rows if r['mode']==mode]
        result[mode]={k:pair(sample,'114','115',k) for k in ('warm','first')}
        for op in (('edit',) if public else ('edit','rerun','warm_response','all_response','schema')):
            result[mode][op]={key:stats([x[op] for x in sample if x['route']==key]) for key in ('114','115')}
    return result

def desktop():
    # Resolve the bundled calculator even when Python -I omits the script directory.
    import importlib.util
    spec=importlib.util.spec_from_file_location('desktop_statistics',ROOT/'verification/compare_114.py')
    helper=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    contrast,distribution=helper.contrast,helper.distribution
    data=read('desktop-pairs-115.json')
    assert data['inference'] is False and data['inventory']==NEW and data['engine']==ENGINE
    assert data['separateDesktop'] and not data['focused'] and data['unchanged'] and data['restored']
    assert data['mounts']==data['peak']==1
    rows=data['rows']
    assert len(rows)==40 and len({x['data'] for x in rows})==20
    direct,cell=[],[]
    for i in range(20):
        a,b=rows[2*i:2*i+2]
        if i%2==0:a,b=b,a
        assert a['route']=='parallel' and b['route']=='cell' and a['requests']==3 and b['requests']==2
        assert a['answer']==b['answer'] and a['data']==b['data'] and a['parts']==b['parts']
        assert len(a['parts'])==4 and a['finalMs']>0 and b['finalMs']>0 and a['complete'] and b['complete']
        direct.append(a['finalMs'])
        cell.append(b['finalMs'])
    return dict(parallel=distribution(direct),cell=distribution(cell),**contrast(direct,cell,1))

def check():
    if not __debug__:
        raise RuntimeError('Запустите Python без -O.')
    p=read('performance-115.json')
    assert p['inventory']==NEW and p['previous']==OLD and p['inference'] is False
    assert sha(ROOT/'evidence/inventory-115.json')==NEW and sha(ROOT/'evidence/inventory-114.json')==OLD
    result={'start':{},'sessions':{},'e7':{},'digest':{}}
    result['stdio']=paired_native(p['stdio'])
    repeat=p['replication']
    assert repeat['complete'] and repeat['count']==20 and repeat['model'] is None
    assert repeat['inventory']=={'114':OLD,'115':NEW}
    assert repeat['script']==sha(ROOT/'tests/warm_115.py') and repeat['client']==sha(ROOT/'tests/session_client.py')
    result['replication']=paired_native(repeat['rows'],True)
    cold=p['cold']
    assert cold['complete'] and cold['model'] is None and cold['previous']==OLD and cold['inventory']==NEW
    assert cold['script']==sha(ROOT/'tests/startup_115.py') and cold['client']==repeat['client']
    assert len(cold['rows'])==108 and all(r['ok'] for r in cold['rows'])
    orders=[]
    for block in range(36):
        order=[r for r in cold['rows'] if r['block']==block]
        assert [r['order'] for r in order]==[0,1,2] and {r['route'] for r in order}=={'ui','compute','old'}
        orders.append(tuple(r['route'] for r in order))
    assert len(set(orders))==6 and all(orders.count(o)==6 for o in orders)
    for k in ('ui','compute'):
        result['start'][k]=pair(cold['rows'],'old',k,'total_ms',36)
    assert set(p['sessions'])=={'node','python','bun','ps-expression'}
    for key,rows in p['sessions'].items():
        assert len(rows)==40 and all(r['ok'] for r in rows)
        result['sessions'][key]=pair(rows,'isolated','session','ms')
    assert len(p['e7'])==60 and len(p['e7Cold'])==40 and all(r['verified'] for r in p['e7']+p['e7Cold'])
    assert all(r['requests']==(11 if r['route']=='pages' else 1) for r in p['e7']+p['e7Cold'])
    for key in ('powershell','python'):
        result['e7'][key]=pair(p['e7'],'pages',key,'ms')
    result['e7']['coldPowerShell']=pair(p['e7Cold'],'pages','powershell','total_ms')
    assert len(p['reader'])==20 and all(r['ok'] for r in p['reader'])
    result['e7']['register']=stats([r['ms'] for r in p['reader']])
    assert len(p['digest'])==40 and len({r['digest'] for r in p['digest']})==1
    for key in ('inside','fetch'):
        rows=[r for r in p['digest'] if r['method']==key]
        assert len(rows)==20 and all(r['valid'] and r['n']==262144 and r['requests']==(1 if key=='inside' else 9) for r in rows)
        result['digest'][key]={'ms':stats([r['ms'] for r in rows]),'bytes':stats([r['wire'] for r in rows])}
    result['desktop']=desktop()
    return result

if __name__=='__main__':
    report=check()
    assert report==read('comparison-115.json')
    for key in ('stdio','replication'):
        for mode,values in report[key].items():
            w=values['warm']
            print(key,mode,w['base']['median'],'→',w['new']['median'],'мс, парный выигрыш',w['paired'],'%, 95% ДИ',w['low'],w['high'])
    print('Пересчитаны два независимых измерения stdio, контроль старта, четыре среды, чтение реестра и потока, 20 пар маршрутов Desktop.')
