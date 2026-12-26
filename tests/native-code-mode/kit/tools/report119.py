"""Turn the portable evidence into a searchable self-contained reference. No network."""
from pathlib import Path
import json,sys,hashlib,base64,re
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
FILE='docs/native-1.0.19.html'
def material(root=ROOT):
    if (root/'evidence/manifest-119.txt').is_file():
        import tempfile
        sys.path.insert(0,str(root/'tests'))
        import snapshot119
        with tempfile.TemporaryDirectory(prefix='native-docs-119-')as temp:
            restored=Path(temp).resolve()
            snapshot119.check(root,materialize=restored)
            return material(restored)
    read=lambda key:json.loads((root/'evidence'/(key+'-119.json')).read_bytes())
    skills=read('commands')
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
    all_packages=read('catalog')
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
    return dict(commands=ordered,packages=all_packages,screened=seen,reasons=screening['reasons'],frames=frames,stats=read('paired')['metrics'])
def render(root=ROOT):
    page=(root/'tools/report119.html').read_text('utf8')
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
