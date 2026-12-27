"""Собрать или независимо проверить автономную галерею Native."""
from pathlib import Path
import base64,hashlib,json,re,sys,struct
ROOT=Path(__file__).resolve().parents[1]
PUBLIC='docs/native-1.0.23.html'
def digest(data):return hashlib.sha256(data).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def enc(t):return json.dumps(t,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
def ready(test,target):
    if not test:raise ValueError(target)
def proof(path):
    b=path.read_bytes()
    ready(b.startswith(b'\x89PNG\r\n\x1a\n'),path)
    return dict(sha=digest(b),size=list(struct.unpack('>II',b[16:24])))
def cards(root,shots):
    q=root/'plugins/native-code-mode'
    eng=read(root/'evidence/geometry-123.json')['engine']
    file=q/'native-releases'/eng/'native-workbench.mjs'
    if not file.exists():
        import sys
        sys.path.insert(0,str(root/'tests'))
        import snapshot123
        name=file.relative_to(root).as_posix()
        file=snapshot123.resolve(name,snapshot123.previous(root)[name],root)
    s=file.read_text(encoding='utf-8')
    ops=dict(re.findall(r"^  '?([\w.]+)'?:'([^'\n]+)',\s*$",s.split('const topics={',1)[1].split('};',1)[0],re.M))
    skills={}
    for path in sorted((q/'skills').glob('*/agents/openai.yaml')):
        fields=dict(re.findall(r'^  (\w+): (".*")\s*$',path.read_text(encoding='utf-8'),re.M))
        skills[path.parents[1].name]=[json.loads(fields[k]) for k in ('display_name','short_description','default_prompt')]
    ready(len(skills)==22 and len(ops)==46,(len(skills),len(ops)))
    m=read(root/'evidence/matched-123.json')['summary']
    c=read(root/'evidence/connect-123.json')['summary']
    a=read(root/'evidence/agents-123.json')['releasedPrompt']
    return dict(skills=skills,ops=ops,agent=[[x.get('choice'),x['selected'],x['exact'],x['finish']] for x in a],
        stats={k:m[k] for k in ('first','reuse','batch','lookup','connection')},extra={k:c[k] for k in ('opened','connected_ms')},images=shots)
def embedded(path):
    return json.loads(path.read_text(encoding='utf-8').split('<script id="payload" type="application/json">',1)[1].split('</script>',1)[0])['images']
def get_frames(root,source):
    e=root/'evidence';info=read(e/'geometry-123.json')
    frames=read(source/'results.json')
    ready(not frames.get('privateFrames') and not frames['errors'] and frames['html']==info['compiled'],'Входные данные')
    shots={};proofs={}
    for r in frames['results']:
        name=r['id']
        ready(r['stable'] and -1<=r['clip']<=0 and not any(r[k] for k in ('over','clipped','violations')),name)
        p=source/(name+'.png')
        proofs[name]=proof(p)
        shots[name]=base64.b64encode(p.read_bytes()).decode('ascii')
    ready(len(shots)==360,'Неполный набор снимков')
    target=e/'pixels-123.json';obj=dict(inventory=info['inventory'],compiled=frames['html'],browser=frames['browser'],shots=proofs)
    if target.exists():ready(read(target)==obj,'Кадры изменились')
    else:target.write_bytes((enc(obj)+'\n').encode())
    return shots
def extras(root,work):
    shots={};e=read(root/'evidence/desktop-123.json')
    for group,folder,prefix,suffix in [('at100','mp-local123','seen-','-view'),('at125','mp-final123','scale-421-',''),('actions','mp-final123','feat-421-','')]:
        for k,row in e[group].items():
            p=root/'work'/folder/(prefix+k+suffix+'.png')
            ready(proof(p)['sha']==row['shot'],p)
            shots[group+'-'+k]=base64.b64encode(p.read_bytes()).decode('ascii')
    ready(len(shots)==35,len(shots))
    for p in sorted((work/'screens/scale-base').glob('*.png')):
        shots['old-'+p.stem]=base64.b64encode(p.read_bytes()).decode('ascii')
    return shots
def render(root=ROOT,source=None,local=None):
    shots=embedded(root/PUBLIC) if source is None else get_frames(root,source)
    p=read(root/'evidence/pixels-123.json')
    ready(list(shots)==list(p['shots']) and len(shots)==360,'Набор снимков')
    for name,v in shots.items():
        b=base64.b64decode(v,validate=True)
        ready(digest(b)==p['shots'][name]['sha'] and list(struct.unpack('>II',b[16:24]))==p['shots'][name]['size'],name)
    if local:shots.update(extras(root,local))
    tpl=(root/'tools/report123.html.in').read_text(encoding='utf-8')
    ready(tpl.count('__ATLAS__')==1,'Шаблон')
    return tpl.replace('__ATLAS__',enc(cards(root,shots))).encode('utf-8')
if __name__=='__main__':
    target=ROOT/PUBLIC
    if len(sys.argv)>1 and sys.argv[1]=='build':
        work=Path(sys.argv[2]).resolve()
        b=render(ROOT,work/'screens/scale-atlas')
        ready(len(b)<12_000_000,len(b))
        target.write_bytes(b)
        (work/'Native-1.0.23-Desktop.html').write_bytes(render(ROOT,local=work))
    ready(render()==target.read_bytes(),target)
    print(target.name,target.stat().st_size,digest(target.read_bytes()))
