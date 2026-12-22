"""Verify the historical disclosure against the responses received by a real installed client."""
from pathlib import Path
import sys,json,hashlib,re
sys.dont_write_bytecode=True
root=Path(__file__).resolve().parents[1]
desk=root/'work/desktop-plugin'
def read(f):return json.loads(f.read_bytes())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def plain(s):return re.sub(r'\s+',' ',s).strip()
def verify(n,recheck=None,*,previous_release=False):
    assert __debug__ and 0<n<1000
    source=desk/f'guard-{n}.json'
    guard=read(source)
    assert guard['accepted'] and guard['history'] and guard['allHistory']
    assert guard['signed'] and guard['loader'] and guard['returned'] and guard['currentDesktopPreserved'] and not guard['testFocused']
    assert guard['inventory']==sha(root/'inventory.json')
    origin=guard['inventory']
    if previous_release:
        origin=sha(root/'evidence/inventory-107.json')
        assert origin=='918377d9299439cfc58fb42fa96910258e478557624fa3c545e97302b43ae599'
        before=read(root/'evidence/history-107.json')
        assert before['ok'] and before['inventory']==origin and guard['inventory']!=origin
        originals={s['name']:s['proof'] for s in before['scenes']}
    folder=desk/f'frames-{n}'
    renderer=folder/'renderer.json'
    r=read(renderer)
    assert guard['app']==r['pid'] and not r.get('error')
    scenes=r['scenes']
    assert len({scene['thread']for scene in scenes})==len(scenes)==3
    assert {sc['name']for sc in scenes}=={'groups','follow','dense'}
    marks=dict(inventory=guard['inventory'],guard=sha(source),renderer=sha(renderer),script=sha(Path(__file__)),
               attempt=n,app=r['app'],pid=r['pid'],mounted=r['mounts']['peak'],scenes=[],errors=[])
    count=0
    marks['sourceInventory']=origin
    extra={}
    if recheck is not None:
        path=desk/f'guard-{recheck}.json'
        sub=read(path)
        assert sub['accepted'] and sub['prefixHistory'] and sub['signed'] and sub['returned'] and sub['loader']
        assert sub['currentDesktopPreserved'] and not sub['testFocused'] and sub['inventory']==guard['inventory']
        other=desk/f'frames-{recheck}/renderer.json'
        c=read(other)
        assert c['pid']==sub['app'] and c['mounts']['peak']==1 and not c.get('error')
        scene,=c['scenes']
        assert scene['name']=='dense' and sub['historyCheck']['dense']['intact']
        corr=next(x for x in scenes if x['name']=='dense')
        assert corr['thread']==scene['thread'] and corr['source']==scene['source']
        for r in scene['history']['states']:
            assert r['clicked']==r['closed']==r['label'] and r['before']==r['during']==1
            assert r['details']['aria']=='true' and r['after']['aria']=='false'
            extra[r['label']]=r['details']['near']
        marks['exactRowCheck']=dict(n=recheck,guard=sha(path),renderer=sha(other),matches=len(extra))
    for scene in scenes:
        nm=scene['name']
        proof=(desk/scene['source']).resolve(strict=True)
        assert proof.is_relative_to(desk/'audit') and guard['historyCheck'][nm]['intact']
        raw=read(proof)
        if previous_release:assert sha(proof)==originals[nm]
        assert raw['archive']==origin and raw['thread']==scene['thread']
        old=scene['history']
        ops=[a for a in raw['ops']if a['type']=='mcpToolCall']
        expect={q['arguments']['title']:q for q in ops}
        assert len(ops)==len(expect)==old['calls']
        names=old['rows']['titles']
        assert len(names)==len(set(names))==len(expect)-1
        latest,=set(expect)-set(names)
        assert latest in [t['label'] for t in scene['initial']['tabs']]
        assert len(old['states'])==len(names)
        checked=dict(name=nm,proof=sha(proof),calls=len(expect),tabs=len(scene['initial']['tabs']),live=latest,rows=[])
        for j,test in enumerate(old['states']):
            label=test['label'];ev=expect[label];assert label==names[j]
            opened,closed=test['details'],test['after']
            p=scene['prefix']+'-history-'
            expected=[i.get('text','')for i in ev['result']['content'] if i['type']=='text' and i.get('text','').strip()]
            query=plain(opened['near'])
            # Compare a complete short report and a distinctive prefix for very long outputs.
            prefix=plain(expected[0])[:195] if expected else ''
            marker=prefix and prefix in query
            if label in extra:
                assert nm=='dense' and any(x!=label and x.startswith(label) for x in names)
                marker=prefix and prefix in plain(extra.pop(label))
            if ev['arguments'].get('job_id')and ev['arguments'].get('offset')is not None:
                marker=marker or '0000 · Э7 · Точка контроля' in query
            checks=dict(label=test['closed']==test['clicked']==label,oneRow=opened['matched']==closed['matched']==1,
                        controlled=opened.get('aria')=='true'and closed.get('aria')=='false',
                        single=opened['frames']==closed['frames']==1,stable=test['before']==test['during'],
                        collapsed=opened['bytes']>closed['bytes'],source=bool(marker))
            checked['rows'].append(dict(label=label,checks=checks,opened=sha(folder/(p+'detail-'+str(j)+'.png')),
                                        closed=sha(folder/(p+'return-'+str(j)+'.png'))))
            if not all(checks.values()):
                marks['errors'].append([nm,j,[k for k,v in checks.items()if not v]])
            count+=1
        marks['scenes'].append(checked)
    assert not extra
    marks.update(verified=count,ok=count==97 and not marks['errors']and marks['mounted']==3)
    target=root/'evidence'/f'history-{n}.json'
    if target.exists():assert read(target)==marks
    else:target.write_text(json.dumps(marks,ensure_ascii=False,indent=2),'utf8')
    print(count,marks['mounted'],len(marks['errors']),marks['errors'][:6])
    assert marks['ok']
if __name__=='__main__':
    previous='--from-107' in sys.argv[1:]
    verify(*(int(s) for s in sys.argv[1:] if s!='--from-107'),previous_release=previous)
