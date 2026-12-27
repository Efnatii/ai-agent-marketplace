"""Validate a deterministic choice corpus, separately from the 1.0.26 provider evidence."""
from pathlib import Path
import json,hashlib
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def need(ok,what):
    if not ok:raise ValueError(what)
def verify_guidance(root):
    evidence=root/'evidence'
    get=lambda key:json.loads((evidence/key).read_bytes())
    old=get('inventory-126.json')
    record=get('guidance-127.json')
    plugin='plugins/native-code-mode/'
    first=plugin+'skills/native-execution/SKILL.md'
    read=plugin+'skills/native-read/SKILL.md'
    need(record['previous']==sha(evidence/'inventory-126.json')and record['inventory']==sha(root/'inventory.json'),'Sources')
    need(record['inference']is False and record['planned']==48,'Scope')
    need(record['node']==get('regression-127.json')['node'],'Runtime')
    need(record['test']==sha(root/'tests/guidance_127.mjs')and record['catalogTest']==sha(root/'tests/coverage_127.mjs'),'Tests')
    positions=get('routes-local127.json')['workbench']
    baseline=['document.read','table.diff','recipe.save','table.page','catalog','kit']
    targets=['document.read','table.diff','recipe.search','table.check','catalog','profile']
    rows=record['rows']
    need(len(rows)==len(set(row['prompt']for row in rows))==48,'Corpus')
    spec=(root/'tests/guidance_127.mjs').read_text('utf8').split('export const examples = ',1)[1].split('];',1)[0]+']'
    expected=json.loads(spec)
    need([[row['expected'],row['prompt']]for row in rows]==expected,'Examples')
    need([r['old'][0]for r in rows[:6]]==baseline and [r['expected']for r in rows[:6]]==targets,'Baseline')
    need(positions==[dict(v='1.0.27',first=x)for x in targets],'App Server')
    def first_count(key):
        return sum(bool(x[key]) and x[key][0]==x['expected'] for x in rows)
    need(first_count('old')==25 and first_count('new')==48 and all(len(r['new'])<=3 for r in rows),'First position')
    cov=record['coverage']
    need(cov['version']=='1.0.27'and (cov['early'],cov['rejected'])==(3,7),'Checks')
    need(len(cov['topics'])==len(set(cov['topics']))==16 and len(set(cov['actions']))==len(cov['actions'])==46,'Operations')
    need(set(cov['topics'])=={k.split('.')[0]for k in cov['actions']},'Sections')
    iface=get('interface-126.json')
    canonical=json.dumps(iface,ensure_ascii=False,separators=(',',':')).encode()
    need(record['priorSchema']==record['schema']==hashlib.sha256(canonical).hexdigest(),'App Server tool schema')
    need(sha(root/first)==old[first]and sha(root/read)!=old[read],'General and selected instructions')
    text=(root/read).read_text('utf8')
    example=json.loads(text.split('```json\n',1)[1].split('\n```',1)[0])
    need(example['op']=='document.read'and example['inputs']=={'path':'Ведомость.xlsx'} and 'no_cached_formula'in text,'Skill example')
    return len(rows)
if __name__=='__main__':print(verify_guidance(Path(__file__).resolve().parents[1]))
