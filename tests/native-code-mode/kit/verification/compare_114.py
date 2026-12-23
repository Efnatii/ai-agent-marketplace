"""Проверка неизменяемых результатов 1.0.14. Повторные сетевые запросы не нужны."""
from collections import Counter
from hashlib import sha256
import json, math, random
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
OLD = 'c388a891f03bf9bd721db1bc58f27d97b406660bf49be4fc960f31577a787ca3'
NEW = 'd4acc17ed7606484cafe4d90b3bbb3de7f8ca590b69fb5dac69fecb2d2e8157c'
ENGINES = ['native-dcd223eca258f203','native-b2e04a352cfb5451']
VERSIONS = ['1.0.13','1.0.14']
EXPECT = {
    'kns': dict(top='TopPart',children='Parts',item='Part',source='template.api7-object-access'),
    'e7': dict(page=10,key='DOOR_SERVICE',position='SQ-S',quantity=None,aux='ON',blocked='QF3 CLOSE')
}
INPUTS = {
    'kns': dict(step='19cffc5f2a42125d5a094d97add88d6cecdd15200d4b720513cdc8e0de038d31',
                rg='26402b94f1a2b8ebeebd3585e23cad276f93e9885b4493f4b63e2536087565c2',
                selection='3c2132ccd56d285b1fc236284cbd7411d26ce1c2582d47b8c3343a90aef4f3a3'),
    'e7': dict(csv='10acf91dfb1ca82eaee1c42a709b8526c38ffc5c62dd42c081b40838e4aafee3',
               aux='b5f19491fb4f22d187d0f8e724181b46f8dba3e7bdd6387396e4160d4ad95c14')
}
def read(name):
    return json.loads((ROOT/'evidence'/name).read_bytes())

def pack(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',',':'))

def fingerprint(value):
    return sha256(pack(value).encode()).hexdigest()

def pct(seq,q=.9):
    return sorted(seq)[math.ceil(q*len(seq))-1]

def distribution(seq):
    return dict(median=round(median(seq),3), p90=round(pct(seq),3), maximum=round(max(seq),3))

def contrast(a,b,unit):
    assert len(a)==len(b)==20 and unit in (1,2)
    gains=[1-y/x for x,y in zip(a,b)]
    rng=random.Random(4373)
    groups=20//unit
    dist=sorted(median([gains[i*unit+j] for i in rng.choices(range(groups),k=groups) for j in range(unit)]) for _ in range(50_000))
    low,high=dist[1249],dist[48749]
    return dict(pairs=len(a),medianGain=round(100*median(gains),4),paired95=[round(100*n,4) for n in (low,high)],
        changeP90=round(100*(pct(b)/pct(a)-1),4),
        thresholds=median(gains)>=.15 and low>0 and pct(b)<=1.10*pct(a))

def validate_turn(t,case,pins):
    assert t['heat'] in ('cold','warm') and t['ms']>0 and t['requests']==2
    assert t['verifiedInput'] and t['trusted'] and t['returned']
    assert pack(t['verified'])==pack(EXPECT[case])
    c=t['check']
    assert all(x['status']=='completed' for x in t['calls'])
    if case=='kns':
        events={v['name']:v for v in c['events']}
        assert c['pages']==6 and c['detailBytes']==11144 and c['item']==t['verified']['source']
        assert set(events)=={'rg','catalog','sdk','detail','verify'} and all(e['bytes']>0 for e in events.values())
        assert min(events[k]['end'] for k in ('catalog','sdk'))>max(events[k]['start'] for k in ('catalog','sdk'))
        assert c['overlap']>0 and events['detail']['start']>=max(events[k]['end'] for k in ('catalog','sdk'))
        assert events['verify']['start']>=events['detail']['end']
        assert Counter(v['name'] for v in t['calls'])==Counter(js=2,kompas3d_search_catalog=1,kompas3d_search_sdk=1,kompas3d_read_catalog=1)
    else:
        assert c['unique'] and c['last']==c['rows']==100 and c['amount']==56761 and c['aux']=='ON' and c['position']=='SQ-S'
        assert sorted(e[0] for e in c['timing'])==list(range(11))
        assert [v['name'] for v in t['calls']]==['js']*11
    ep=t['endpoint']
    assert ep['route']==pins['endpoint'] and ep['service']=='standard'
    assert 0<=ep['totalMs']<=t['ms']+2
    if ep['http']==200:
        assert ep['model']==pins['endpoint'] and ep['provider']==pins['provider'] and ep['usage']['cost']==0 and t['modelOk']
        assert ep['usage']['total_tokens']==ep['usage']['prompt_tokens']+ep['usage']['completion_tokens']
    else:
        assert ep['http']==503 and ep['failure']=='http-503' and not t['modelOk']
    wrong=[k for k,v in EXPECT[case].items() if t['normalized'].get(k)!=fingerprint(v)]
    assert wrong==t['wrong'] and t['correct']==(not wrong and not t['unexpected'])
    assert t['accepted']==t['ok']==(t['correct'] and t['modelOk'] and ep.get('finish')=='stop')
    assert t['finalHash']==(t['answer'] if t['accepted'] else fingerprint(pack(t['verified'])))

def live(data,case):
    pins,rows=data['pinned'],data['observations']
    assert pins['inventories']==[OLD,NEW] and pins['case']==case and pins['inputs']==INPUTS[case]
    assert pins['speed']==pins['tier']=='standard' and pins['freeOnly'] is True and pins['endpoint'].endswith(':free')
    assert pins['launcher']=='openrouter/'+pins['endpoint'] and pins['provider']=='Nvidia'
    assert pins['approval']=='never' and pins['sandbox']=='readOnly' and pins['openrouterAutoPilot']
    assert len(rows)==20 and len(set(r['config'] for r in rows))==1
    assert len(set(r['schema'] for r in rows))==2
    assert len({t['endpoint']['fingerprint'] for r in rows for t in r['turns']})==1
    assert len({t['question'] for r in rows for t in r['turns']})==1
    assert len({t['raw'] for r in rows for t in r['turns']})==40
    for index,a in enumerate(rows):
        b,place=divmod(index,2)
        i=(b+int(case=='e7')+place)%2
        assert (a['block'],a['place'],a['i'])==(b,place,i)
        assert a['version']==VERSIONS[i] and a['engine']==ENGINES[i]
        assert a['setupMs']>0 and not a.get('failed')
        assert [z['heat'] for z in a['turns']]==['cold','warm']
        for z in a['turns']:validate_turn(z,case,pins)
        assert a['ok']==all(t['ok'] for t in a['turns'])
    arms=[[r for r in rows if r['i']==i] for i in [0,1]]
    turns=[[z for r in group for z in r['turns']] for group in arms]
    out=[]
    for group,all_turns in zip(arms,turns):
        assert len({r['entry'] for r in group})==len({r['schema'] for r in group})==1
        success=[t for t in all_turns if t['ok']]
        full=[z['ms']+(group[i//2]['setupMs'] if z['heat']=='cold' else 0) for i,z in enumerate(all_turns)]
        out.append(dict(version=group[0]['version'],modelExact=len(success),returned=sum(t['returned'] for t in all_turns),
            requests=len(all_turns),modelTokensReported=sum(t['endpoint']['usage'].get('total_tokens',0) for t in all_turns),
            usageCount=sum(bool(t['endpoint']['usage']) for t in all_turns),
            http503=sum(t['endpoint']['http']==503 for t in all_turns),
            setup=distribution([r['setupMs'] for r in group]),beforeProvider=distribution([t['beforeFinalMs'] for t in all_turns]),
            provider=distribution([t['endpoint']['totalMs'] for t in all_turns]),
            cold=distribution([t['ms'] for t in all_turns if t['heat']=='cold']),
            warm=distribution([t['ms'] for t in all_turns if t['heat']=='warm']),
            elapsed=distribution([t['ms'] for t in all_turns]),withInitialSetup=distribution(full)))
    c=contrast(*[[t['ms'] for t in tt] for tt in turns],unit=2)
    c['validPairs']=sum(x['ok'] and y['ok'] for x,y in zip(*turns))
    c['speedup']=c['thresholds'] and c['validPairs']==20
    return dict(model=pins['endpoint'],arms=out,**c)

def desktop(data):
    assert data['inference'] is False and data['inventory']==NEW and data['engine']==ENGINES[1]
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
        direct.append(a['finalMs']);cell.append(b['finalMs'])
    return dict(parallel=distribution(direct),cell=distribution(cell),**contrast(direct,cell,1))

def check():
    if not __debug__:raise RuntimeError("Python -O не поддерживается")
    return {**{case:live(read('series-'+case+'-114.json'),case) for case in EXPECT},'desktop':desktop(read('desktop-pairs-114.json'))}

if __name__=='__main__':
    result=check()
    assert result==read('comparison-114.json')
    print(json.dumps(result,indent=2,ensure_ascii=False))
