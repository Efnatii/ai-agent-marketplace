"""Verify retained UI state on a long conversation and on returns to it."""
from pathlib import Path
import collections,hashlib,statistics,sys,json
from datetime import datetime
root=Path(__file__).resolve().parents[1]
desk=root/'work'/'desktop-plugin'
def load(p):return json.loads(p.read_bytes().decode('utf-8-sig'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(n):
    assert __debug__ and n.isdecimal()
    guard=load(desk/('guard-'+n+'.json'))
    raw=desk/('frames-'+n)/'renderer.json'
    data=load(raw)
    assert guard['accepted'] and guard['app']==data['pid'] and guard['signed'] and guard['motion']
    assert guard['currentDesktopPreserved'] and not guard['testFocused'] and guard['desktopsMatch']
    assert data['mounts']['initial']==0 and not data['exceptions']
    t0=data['mounts']['startedEpochMs']
    logFiles=[]
    warnings=[]
    for f in (Path.home()/'AppData/Local/Codex/logs').glob('*/*/*/*-'+str(data['pid'])+'-t0-*.log'):
        rawLines=f.read_text('utf8',errors='replace').splitlines()
        for line in rawLines:
            if 'ResizeObserver loop' in line:
                epoch=datetime.fromisoformat(line.split(' ',1)[0].replace('Z','+00:00')).timestamp()*1000
                if t0-2000<=epoch<=t0+data['scenes'][-1]['finished']+1000:warnings.append(round(epoch-t0))
        logFiles.append(digest(f))
    seen=set()
    counts=collections.Counter()
    result=dict(source=digest(raw),version=data['profile'],inventory=guard['inventory'],app=data['app'],pid=data['pid'],measurements=[],
      mountEvents=data['mounts']['eventCount'],panelPeakIncludingHidden=data['mounts']['peak'],resizeWarningTimesMs=warnings,logs=logFiles)
    for scene in data['scenes']:
        ident=scene['name']
        counts[ident]+=1
        snapshot=load(desk/scene['source'])
        assert snapshot['thread']==scene['thread'] and snapshot['archive']==guard['inventory']
        calls=[e for e in snapshot['ops']if e['type']=='mcpToolCall']
        # The error control contains three intentional application failures.
        assert sum(e['status']=='failed' for e in calls)==(3 if ident=='error' else 0),ident
        motion=scene['motion']
        assert motion['peak']==1 and motion['frames']>=2 and motion['log']
        assert scene['matched']['visibility']=='visible' and scene['matched']['byCaption']
        assert motion['log'][-1]['rects'] and motion['ms']-motion['log'][-1]['t']>=1700
        assert scene['crop']['visible']==1
        state=scene['initial']
        tabs=state['tabs']
        assert sum(t['selected']for t in tabs)==1
        if ident=='dense':
            assert len(calls)==84
            assert len(tabs)==40 and len([t for t in tabs if t['label'].startswith('Код Code Mode')])==5
            labels=[t['label'] for t in tabs if not t['label'].startswith('Код Code Mode')]
            expected={f'Сверить позицию {i} в группе {k}'for i in range(1,8)for k in range(8,13)}
            assert set(labels)==expected and all(not t['failure']for t in tabs)
            assert next(t['label']for t in tabs if t['selected']).endswith('группе 12')
            assert state['tabStrip']['scrollBar']=='none' and state['tabStrip']['scrollWidth']>state['tabStrip']['width']
        result['measurements'].append(dict(scenario=ident,returning=ident in seen,invocations=len(calls),ms=scene['loaded'],
         visiblePeak=motion['peak'],tabs=len(tabs),stableMs=round(motion['ms']-motion['log'][-1]['t']),frameCount=motion['frames'],
         maxFrameGap=round(motion['maxGap']),longTasks=motion['longTasks'],layout=motion['log'],source=digest(desk/scene['source'])))
        seen.add(ident)
    assert data['mounts']['eventCount']==data['mounts']['peak']==len(seen)
    assert counts['dense']>=3
    result.update(uniqueChats=len(seen),returnDenseMs=[r['ms']for r in result['measurements']if r['scenario']=='dense' and r['returning']],
      maxVisible=max(r['visiblePeak']for r in result['measurements']),accepted=True)
    file=root/'evidence'/('motion-'+n+'.json')
    serial=json.dumps(result,ensure_ascii=False,indent=2)
    if file.exists():assert file.read_text('utf-8')==serial
    else:file.write_text(serial,'utf8')
    print(n,len(seen),'chats',len(result['measurements']),'visits',result['returnDenseMs'],'ms',len(warnings),'resize warnings')
if __name__=='__main__':check(sys.argv[1])
