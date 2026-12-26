"""Turn the portable evidence into a searchable self-contained reference. No network."""
from pathlib import Path
import json,sys,hashlib,base64,re
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
FILE='docs/native-1.0.20.html'
def material(root=ROOT):
    read=lambda key:json.loads((root/'evidence'/(key+'-119.json')).read_bytes())
    current=lambda key:json.loads((root/'evidence'/(key+'-120.json')).read_bytes())
    skills=current('commands')
    items={s['command']:s for s in skills['commands']}
    ordered=[]
    for n in 'install link mod settings find read env edit jobs execution'.split():
        entry=items['$native-'+n]
        path=root/'plugins/native-code-mode/skills'/('native-'+n)
        assert hashlib.sha256((path/'SKILL.md').read_bytes()).hexdigest()==entry['hash']
        info=(path/'agents/openai.yaml').read_text('utf8')
        desc=json.loads(re.search(r'(?m)^\s*short_description:\s*(.+)$',info)[1])
        ordered.append([n,entry['title'],desc])
    actual=read('roundtrips')['imports']
    all_packages=current('catalog')
    bun=read('catalogFlow')['result']['bun']['verified']
    node=read('roundtrips')['node']
    for lang,entries in all_packages.items():
        for v in entries:
            key=v['name']
            if lang=='node'and actual['node'].get(key)!=1 and key in actual['node']:
                assert v.get('mode')=='isolated'and all(mode['ids'].get(key)==1 for mode in node.values())
            if lang=='bun':v['checked']=key in bun
            elif lang=='program':v['checked']=key in {'ruff.exe','csv2json','tsc'}
            else:v['checked']=key in actual[lang]or (key=='native-documents'and lang=='python')
    screening=read('selection')
    seen=[[e.get(k) or ''for k in ('registry','name','version','decision')]for e in screening['rows']]
    frames=read('screens')
    assert len(frames)==28
    for entry in frames:
        assert hashlib.sha256(base64.b64decode(entry['png'],validate=True)).hexdigest()==entry['sha256']
    scenarios=[]
    for key in ['a','b']:
        old=current('control-'+key)['samples']
        new=current('selection-'+key)['samples']
        for prev,next in zip(old,new,strict=True):
            assert prev['q']==next['q']and prev['expected']==next['expected'] and next['ok']
            scenarios.append([next['q'],prev['answer'],next['answer'],next['expected'],next['invalid']])
    stats=current('paired-recovery')['metrics_after_recovery']
    stats['catalog']=current('catalog-pairs')['stats']
    return dict(commands=ordered,packages=all_packages,screened=seen,reasons=screening['reasons'],frames=frames,stats=stats,scenarios=scenarios)
def render(root=ROOT):
    page=(root/'tools/report120.html').read_text('utf8')
    assert page.count('@@DATA@@')==1
    data=json.dumps(material(root),ensure_ascii=False,separators=(',',':')).replace('&','\\u0026').replace('<','\\u003c').replace('>','\\u003e')
    return page.replace('@@DATA@@',data).encode('utf8')
def verify(root=ROOT):
    actual=(root/FILE).read_bytes()
    assert actual==render(root)
    assert not re.search(rb'(?i)[a-z]:[\\/]+users[\\/]|<script\s+src|<link\s+href=|fetch\(',actual)
    return hashlib.sha256(actual).hexdigest()
if __name__=='__main__':
    if '--build'in sys.argv:(ROOT/FILE).write_bytes(render())
    print(verify())
