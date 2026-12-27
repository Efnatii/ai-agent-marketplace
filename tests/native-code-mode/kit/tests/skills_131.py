"""Recreate request bodies and check the source of each actual first decision."""
from pathlib import Path
import re,sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from skills_128 import links,read,sha
from choice129 import request,pack,digest
import snapshot130 as prior
def validate(root):
    assert __debug__
    plug=root/'plugins/native-code-mode'
    skills=links(plug)
    assert len(skills)==22 and skills['native-execution']=='js'
    log=read(root/'evidence/choices-131.json')
    assert log['inventory']==sha(root/'inventory.json') and not log['executedGeneratedCode']
    assert (log['network'],log['requested'],log['speed'])==('openrouter/free','openrouter/openrouter-free','standard')
    old='plugins/native-code-mode/skills/native-execution/SKILL.md'
    original=prior.previous(root)
    prev=prior.resolve(old,original[old],root)
    assert sha(prev)==original[old]
    cases=root/'tests/first-131.json'
    actions=root/'tests/first-actions-131.json'
    assert sha(cases)==log['tasks']and sha(actions)==log['actions']
    tasks=read(cases)
    approved=read(actions)
    assert len(tasks)==12 and len(approved)==4
    keys=set()
    def record(r):
        assert r['http']==200 and r['ms']>0 and r['backend']and not r['generatedExecuted']
        assert not r['usage']['cost'] and r['request_bytes']>0 and r['calls']>=0
        assert re.fullmatch('[a-f0-9]{64}',r['response']) and re.fullmatch('[a-f0-9]{64}',r['key'])
        assert r['key']not in keys
        keys.add(r['key'])
    for side,doc,schema in [('original',prev,'interface-130.json'),('candidate',root/old,'interface-131.json')]:
        rule=doc.read_text('utf-8-sig').split('---',2)[2].strip()
        ins=root/'evidence'/schema
        spec=read(ins)
        assert spec['name']=='mcp__native_js__js'and spec['parameters']['required']==['title']
        assert len(log[side])==len(tasks)
        if side=='candidate':
            assert log['skill']==sha(doc) and log['schema']==sha(ins) and log['delivered']==len(rule)<4950
            assert all(x in rule for x in ('flow.auto','mcp__native_js__js','native-install','exec_command','inputs.language'))
            assert 'inputs.query' in spec['description']
            assert {'node','bun','ts','typescript','auto','python','powershell'}<=set(spec['parameters']['properties']['language']['enum'])
        for i,((tag,scenario,language,want,question),row)in enumerate(zip(tasks,log[side])):
            record(row)
            assert (row['case'],row['scenario'],row['language'])==(tag,scenario,language)
            raw=request(rule,spec,i,question)
            wire=pack(raw).encode()
            assert raw['model']==log['network']and raw['service_tier']=='default'and not raw['store']
            assert row['key']==digest(wire)and row['request_bytes']==len(wire)
            calls=row['actions']
            assert len(calls)==row['calls']
            assert row['searchFirst']==(bool(calls) and all(x in ('get-module','catalog','help')for x in calls))
            if side=='candidate'and scenario=='clean':
                q=approved[i]
                assert q['case']==tag and q['lang']==language and q['want']==want
                assert q['key']==row['key'] and len(q['queries'])==len(calls)
                assert calls==[v.get('op','catalog')for v in q['queries']]
                record(row['second'])
                assert row['second']['calls']==1 and q['secondKey']==row['second']['key']
                p=q['second']['catalog']
                assert p['manager'] is True and (p['language'],p['query'])==(language,want)
            if scenario=='simple':assert calls==['direct-'+language]
    prior_lookup=[sum(row['searchFirst'] for row in log[side] if row['scenario']=='clean') for side in ('original','candidate')]
    assert prior_lookup==[2,4]and len(keys)==28
    assert len(log['ready'])==4 and all(p['ok']and p['actual'].lower()==p['want'].lower()for p in log['ready'])
    assert log['earlierReply']!=log['managerMessages']
    for group in log['earlierInstallAttempt'].values():
        assert len(group)==4
        for r in group:
            record(r)
            assert r['matched']==all(r[k]is True for k in ('path','argv','mode','title','fields','lang'))
    inj=read(root/'evidence/injection-local131.json')
    for r in inj['rows']:
        k=r['key']
        if k=='baseline':
            assert not r['received'];continue
        actual=(plug/'skills'/k/'SKILL.md').read_text('utf8').split('---',2)[2].strip()
        assert r['selected'] and r['body'][k]['full']and r['body'][k]['body_bytes']==len(actual.encode())
    return dict(skills=len(skills),pairedFirst=24,managerChoices=4,previousManagerMessage=8,lookup=prior_lookup)
if __name__=='__main__':print(validate(Path(__file__).resolve().parents[1]))
