"""Offline check of the exact model inputs, command discovery and scored first actions."""
from pathlib import Path
from collections import Counter
import sys,re
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from skills_128 import links,read,sha,check
from choice129 import request,pack,digest
import snapshot129 as prior
def counts(rows):
    return {k:sum(r[k] for r in rows) for k in ('native','correct','matched')}
def validate(root):
    plug=root/'plugins/native-code-mode'
    skill=plug/'skills/native-execution/SKILL.md'
    skills=links(plug)
    assert len(skills)==22 and skills['native-execution']=='js'
    log=read(root/'evidence/choices-130.json')
    assert __debug__ and log['inventory']==sha(root/'inventory.json')
    assert log['network']=='openrouter/free' and log['requested']=='openrouter/openrouter-free'
    assert log['speed']=='standard' and not log['executedGeneratedCode']
    original=prior.previous(root)
    old='plugins/native-code-mode/skills/native-execution/SKILL.md'
    oldfile=prior.resolve(old,original[old],root)
    assert sha(oldfile)==original[old]
    rows=[]
    for side,doc,signature in [('original',oldfile,'interface-129.json'),('candidate',skill,'interface-130.json')]:
        native=read(root/'evidence'/signature)
        assert native['name']=='mcp__native_js__js' and native['parameters']['required']==['title']
        if side=='candidate':
            props=native['parameters']['properties']
            assert {'bun','node','ts','typescript','auto','python','powershell'}<=set(props['language']['enum'])
            assert 'queries' in props['catalog']['properties']
        rule=doc.read_text('utf-8-sig').split('---',2)[-1].strip()
        assert len(rule)<4950 and '"language":"powershell"' in rule
        if side=='candidate':
            assert log['delivered']==len(rule) and log['skill']==sha(doc) and log['schema']==sha(root/'evidence'/signature)
            assert 'mcp__native_js__js'in rule and 'exec_command'in rule and 'flow.auto'in rule
        for name,source in [('development','real-choice-130.json'),('holdout','holdout-130.json')]:
            group=log['groups'][name]
            prompts=read(root/'tests'/source)
            seq=sorted((r for r in group['rows'] if r['side']==side),key=lambda x:x['i'])
            assert len(seq)==len(prompts)==16 and sha(root/'tests'/source)==group['source']
            assert counts(seq)==group['totals'][side]
            for i,(r,(case,user,lang,want)) in enumerate(zip(seq,prompts)):
                assert (r['i'],r['case'],r['requested'])==(i,case,lang)
                body=request(rule,native,i,user)
                assert body['model']==log['network'] and body['service_tier']=='default'and not body['store']
                assert r['key']==digest(pack(body).encode()) and r['requestBytes']==len(pack(body).encode())
                assert r['http']==200 and r['backend'] and not r['usage'].get('cost') and not r['executed']
                assert re.fullmatch('[a-f0-9]{64}',r['response']) and r['ms']>=0
                assert r['native']==(r['calls']==1 and r['tool']==native['name'])
                assert all(type(r[k])==bool for k in ('native','correct','matched'))
                if r['matched']:
                    assert r['correct'] and r['native'] and r['title'] and r['language']==lang
                    if r['action']=='code':
                        assert want!='new'
                        if lang=='python':assert set(want.split('|'))&set(r['imports'])
                    elif want=='new':assert r['found']==log['newPackages'][lang]
                    else:assert r['found'].lower()in want.split('|')
                rows.append(r)
    assert len({r['key']for r in rows})==64
    return dict(skills=len(skills),requests=len(rows),metrics={g:v['totals']for g,v in log['groups'].items()})
if __name__=='__main__':print(validate(Path(__file__).resolve().parents[1]))
