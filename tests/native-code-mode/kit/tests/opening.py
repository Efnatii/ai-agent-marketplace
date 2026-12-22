"""Reproduce the two saved cells from the earlier cold-open failure without copying any chat."""
from pathlib import Path
import collections,json,hashlib,sys
root=Path(__file__).resolve().parents[1]
desk=root/'work/desktop-plugin'
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def compare(iterations):
    assert __debug__ and len(set(iterations))==len(iterations)>=3
    cells=[sha(root/'tests/tape'/f'cell-{j}.js')for j in (1,2)]
    assert cells==['31a71b3093bcd4a6d45f82854218bc715a6a04580db2bebab9fcdcd3868f99f7','174c9d9cb8e0c8cc919c5972d76d1e6ed24beeb49fdbd9809bf3de532f19ef44']
    result=dict(inventory=sha(root/'inventory.json'),cells=cells,checker=sha(Path(__file__)),windows=[],visits=[],errors=[])
    observed={}
    counts=collections.Counter()
    for i in iterations:
        receipt=desk/f'guard-{i}.json'
        signed=load(receipt)
        assert signed['accepted'] and signed['returned'] and signed['currentDesktopPreserved'] and not signed['testFocused']
        assert signed['signed'] and signed['loader'] and signed['inventory']==result['inventory']
        folder=desk/f'frames-{i}'
        file=folder/'renderer.json'
        data=load(file)
        assert data['pid']==signed['app'] and not data.get('error')
        mounts=data['mounts']
        result['windows'].append(dict(n=i,pid=data['pid'],client=data['app'],width=signed['width'],guard=sha(receipt),
            renderer=sha(file),mounts=mounts['eventCount'],unique=len({sc['thread']for sc in data['scenes']}),exceptions=len(data['exceptions'])))
        if data['exceptions']:result['errors'].append([i,'exceptions'])
        if mounts['eventCount']!=len({sc['thread']for sc in data['scenes']}):result['errors'].append([i,'multiple loads'])
        for sc in data['scenes']:
            name=sc['name']
            if name not in ('opening','opening-error'):continue
            counts[name]+=1
            original=(desk/sc['source']).resolve(strict=True)
            assert original.is_relative_to(desk/'audit') and signed['historyCheck'][name]['intact']
            raw=load(original)
            assert raw['thread']==sc['thread'] and raw['archive']==result['inventory']
            assert observed.setdefault(name,sha(original))==sha(original)
            calls=[q for q in raw['ops']if q['type']=='mcpToolCall']
            assert len(calls)==7
            labels=[q['arguments']['title']for q in calls]
            titles=sc['initial']['tabs']
            tabs=[v['label']for v in titles if not v['label'].startswith('Код Code Mode')]
            failed=[v['label']for v in titles if v['failure'] and not v['label'].startswith('Код Code Mode')]
            active=[v['label'] for v in titles if v['selected']]
            problem=name=='opening-error'
            motion=sc['motion']
            visit=dict(n=i,name=name,source=observed[name],loadedMs=sc['loaded'],tabs=len(titles),failure=failed,
                       selected=active,visible=sc['crop']['visible'],peak=motion['peak'],buttons=len(sc['tabs']),
                       stableMs=round(motion['ms']-motion['log'][-1]['t']),historical=len(sc.get('history',{}).get('states',[])),
                       png=sha(folder/(sc['prefix']+'-window.png')))
            result['visits'].append(visit)
            ok=dict(tabs=len(titles)==9 and sorted(tabs)==sorted(labels),failure=failed==(['Проверить версию выгрузки']if problem else []),
                selected=len(active)==1 and active[0]in labels and active[0].endswith('ведомости') and active[0]!='Сверить строки ведомости',
                visible=visit['peak']==visit['visible']==1,thread=bool(sc['matched']['byCaption']))
            if signed['motion']:ok['stable']=visit['stableMs']>=1700
            if signed['deep']:
                ok['navigation']=len(sc['tabs'])==9 and all((folder/(s['file']+'.png')).is_file()for s in sc['tabs'])
            if signed['history']:
                ok['history']=visit['historical']==6 and all(item['before']==item['during'] and item['label']==item['clicked']==item['closed']
                    and item['details']['aria']=='true' and item['after']['aria']=='false'for item in sc['history']['states'])
            for k,good in ok.items():
                if not good:result['errors'].append([i,name,k])
    assert len({v['pid']for v in result['windows']})==len(iterations)
    assert len({v['client']for v in result['windows']})==1
    result.update(counts=dict(counts),ok=not result['errors']and min(counts.values())>=5)
    fp=root/'evidence'/('opening-'+'-'.join(map(str,iterations))+'.json')
    if fp.is_file():assert load(fp)==result
    else:fp.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
    print(dict(counts),[(s['n'],s['unique'],s['mounts'])for s in result['windows']],result['errors'])
    assert result['ok']
if __name__=='__main__':compare(list(map(int,sys.argv[1:])))
