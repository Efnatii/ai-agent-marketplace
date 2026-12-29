"""Build the numbered map from verified observations, retaining their provenance."""
from pathlib import Path
import sys,json
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tests'))
import check_153

CHAIN={
 'choice':[1,3,4,10,144,155,156,157,158,159,160,161,166,171,172],
 'denied':[12,163],
 'pages':[12,13,163,164,166,168],
 'stream':[50,108,116,118,119,124,162,165],
 'checkpoint':[44,45,167,168,169],
 'recipe':[34,38,39,170],
 'edit':[50,67,97,98,99],
 'advice':[4,5,97,101,107,128,157,159],
 'references':[71,73,97,99,101,104],
}
def load(p):return json.loads(p.read_bytes())
def collect(root=ROOT):
    f=root/'evidence'
    current=load(f/'release-approval-154.json')
    q=load(f/'release-decisions-154.json')
    visual=load(f/'release-display-154.json')
    ext=load(f/'integrations-154.json')
    book=load(root/'docs/usage-153.json')
    earlier={k:load(f/(k+'-153.json'))for k in ('interactions','runtime','market','qualification','regression')}
    older=check_153.coverage(book,earlier)
    for i,n in [(6,'D08'),(122,'D11'),(26,'D20')]:older[i].append(n)
    passed={r['id']:r['refs'] for t in current['lifecycle']['results'] for r in t['out'] if r['ok']}
    assert set(passed)=={'S%02d'%i for i in range(1,16)}
    assert set(CHAIN)==set(current['chains']['results'])
    observed={n:set() for n in older}
    def link(code,nums):
        for n in nums:observed[n].add(code)
    for code,nums in passed.items():link(code,nums)
    ids={row['name']:row['id'] for row in book}
    data=load(f/'data-154.json')
    rt=load(f/'release-scope-154.json')
    for i,test in enumerate(data['results'],1):
        assert test['status']=='pass'
        link('D%02d'%i,[ids[k] for k,n in test['ran'].items() if n and k in ids])
    # These three cases assert the denial, the envelope or the reader itself.
    for i,key in [(6,'D08'),(122,'D11'),(26,'D20')]:link(key,[i])
    for n,key in enumerate(('sql','csharp','c','cpp','rust','julia','r','matlab','octave','lua','wasm'),52):
        assert rt['guest']['isolated-'+key]['exit']==0
        link('guest.'+key,[n])
    for k,ns in {'edits':[97,99,100,101,102,103,106],'transfer':[84,86,88,89,90,91,93,96]}.items():
        assert rt['preflight'][k]['rows']
        link('pre.'+k,ns)
    for k,v in rt['libraries'].items():
        assert v['observed']==v['want']
        link('example.'+v['name'],[int(k)])
    assert len(rt['revision']['final']['cases'])==5 and all(q['ok']for q in rt['revision']['final']['cases'])
    link('revision.wait',[49,50,51,79,97,99,104,108,110,124])
    link('indent.call',[67,123,126])
    for key,nums in CHAIN.items():link('flow.'+key,nums)
    for name,n in [('read',180),('compare',188),('query',187),('recipe',191)]:
        assert current['guides']['results'][name]['calls']
        link('guide.'+name,[n])
    for row in book:
        if row['name'].startswith('$native-'):
            assert row['name'][1:] in current['guides']['skills']
            link(row['name'],[row['id']])
        if row['name'].startswith('view.'):
            key=row['name'].split('.')[1]
            assert any(c['k']==key for c in visual['all']['results'])
            link('view.'+key,[row['id'],46])
    assert ext['bpy']['result']['exact'] and ext['kompas']['verified']
    link('bpy.project',[1,50,72,73,74,77,176,210])
    link('kompas.parts',[211])
    phrases={n:[]for n in older}
    for item in [*q['other']['tasks']['results'],*q['other']['guards']['results'],
                 *q['other']['practical']['results'],*q['other']['fit']['results'],
                 *q['candidate']['results'],*q['actions']['results']]:
        assert item['ok']
        for n in item['refs']:phrases[n].append(item['id'])
    for k in q['other']['specialty']['results']:
        for n in ([202,215] if k['id']==24 else [202] if k['id'] in {2,5,6,9,11,13,15,17,18,19,22} else [215]):
            phrases[n].append('X%02d'%k['id'])
    assert all(v for v in older.values())
    assert {n for n,t in phrases.items()if t}<=set(older)
    for row in book:
        n=row['id']
        row.update(history=older[n],checks=sorted(observed[n]),examples=phrases[n])
        row['origin']='1.0.53'
        if observed[n]:row['origin']='1.0.54'
        row['evidence']={k:('1.0.54 · компонент' if k.startswith('D') and k[1:].isdigit() or k.startswith(('view.','indent.')) else
            '1.0.54 · предыдущая проверка' if k.startswith('bpy.') else
            'КОМПАС MCP' if k=='kompas.parts' else '1.0.54 · выпуск') for k in row['checks']}
        if n==211:row['origin']='КОМПАС MCP'
        row['method']=('Проектный bpy' if n==210 else 'Чтение сборки' if n==211 else
            'Ресурс виджета' if 132<=n<=141 else 'Выполнение примера' if n in {180,187,188,191} else
            'Доставка инструкции' if 173<=n<=194 else 'Действие или параметр')
    return book
if __name__=='__main__':
    rows=collect()
    print(len(rows),sum(bool(x['checks'])for x in rows),sum(bool(x['examples'])for x in rows))
