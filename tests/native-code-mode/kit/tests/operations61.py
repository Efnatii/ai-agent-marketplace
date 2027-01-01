"""Use existing packages for disposable table/document tasks, never install or copy a venv."""
import os,sys,tempfile,json,importlib.util,hashlib,math
from pathlib import Path
from contextlib import contextmanager
sys.dont_write_bytecode=True
from live61 import Host,accepted,receipt,raw_text,unique

@contextmanager
def modules(home):
    target=Path(home).resolve()
    assert (target/'.release61-lab').read_text('utf8').strip()=='synthetic-61'
    assert not (target/'auth.json').exists()
    from importlib.metadata import version
    names=['pyarrow','duckdb','openpyxl','scipy','networkx','docx','numpy']
    paths={name:Path(importlib.util.find_spec(name).origin).parents[1].resolve() for name in names}
    dest=target/'packages/native/python/Lib/site-packages'
    assert dest.resolve().is_relative_to(target)
    v=(target/'packages/native/python/pyvenv.cfg').read_text('utf8')
    assert ('version = '+'.'.join(map(str,sys.version_info[:2]))+'.') in v
    candidates=sorted(set(paths.values())-{dest.resolve()})
    txt=''.join(str(d)+'\n' for d in candidates)
    assert all(d.is_dir() and d.is_absolute() for d in candidates)
    p=dest/('share_'+unique()+'.pth')
    with p.open('xb') as f:f.write(txt.encode('utf8'))
    try:yield {k:version('python-docx' if k=='docx' else k) for k in names}
    finally:
        if p.is_file() and p.read_bytes()==txt.encode('utf8'):p.unlink()

def verify(home,blender=None):
    from openpyxl import Workbook
    from docx import Document
    from scipy.io import savemat
    os.environ['PYTHONDONTWRITEBYTECODE']='1'
    costs=[]
    validations=[]
    with modules(home) as versions, tempfile.TemporaryDirectory(dir=Path(home).parent) as tmp, Host(home,work=tmp) as c:
        base=Path(tmp)
        sample=[{'id':'K1','qty':17},{'id':'K2','qty':25}]
        changed=[{'id':'K1','qty':18},{'id':'K2','qty':25}]
        bad=[*sample,{'id':'K2','qty':7}]
        for name,rows in [('old',sample),('new',changed),('bad',bad)]:
            (base/(name+'.csv')).write_text('id,qty\n'+''.join(r['id']+','+str(r['qty'])+'\n' for r in rows),'utf8')
            (base/(name+'.json')).write_text(json.dumps(rows),'utf8')
            book=Workbook()
            page=book.active
            page.append(['id','qty'])
            for row in rows:page.append([row['id'],row['qty']])
            book.save(base/(name+'.xlsx'))
            book.close()
        doc=Document()
        doc.add_paragraph('Щит К-61')
        doc.add_paragraph('Количество 42')
        doc.save(base/'source.docx')
        for ext in ('txt','md'):(base/('source.'+ext)).write_text('Щит К-61\nКоличество 42\n','utf8')
        savemat(base/'series.mat',{'qty':[17,25]})
        w=c.chat()
        def op(name,**args):
            before=c.counter
            r=c.done(w,title='Сопоставить данные · '+name,op=name,inputs=args)
            s=accepted(r)
            costs.append([name,c.counter-before])
            if name in ('table.diff','table.check'):
                assert s['validation']['op']==name and s['validation']['ok']==(name=='table.diff'),s.get('validation')
                validations.append([name,s['validation']['ok']])
            if isinstance(s.get('result'),dict):return s['result']
            if 'stdout' in s:
                try:return json.loads(raw_text(r))
                except ValueError:pass
            return s
        def show(what,actual):
            print(what,json.dumps(actual,ensure_ascii=False,default=str)[:235],flush=True)
        for ext in ('rows','csv','json','xlsx'):
            def src(name,rows):
                return rows if ext=='rows' else name+'.'+ext
            d=op('table.diff',before=src('old',sample),after=src('new',changed),key='id',audit=True)
            if ext=='rows':show('table.diff',d)
            assert len(d['changed'])==1 and d['unchanged']==1 and d['changed'][0]['key']==['K1'] and not d['added'] and not d['removed'],d
            chk=op('table.check',source=src('bad',bad),key=['id'],required=['qty'])
            if ext=='rows':show('table.check',chk)
            assert chk['ok'] is False and any(t.get('kind')=='duplicate' and t['rows']==[2,3] for t in chk['issues'])
        for ext in ('txt','md','docx'):
            doc=op('document.read',path='source.'+ext)
            if ext=='txt':show('document.read',doc)
            assert any('Количество 42' in str(x) for x in doc['records'])
        q=op('query',sql='select sum(qty) as n from lines',tables={'lines':'old.csv'})
        show('query',q)
        assert int(q['rows'][0]['n'])==42
        cases=['Сравнить таблицы по ключу id CSV','Проверить дубли ключей в таблице Excel','Прочитать текст документа DOCX',
            'Только объясни этот вывод без вызова инструментов','Прочитать XLSX через Python openpyxl',
            'Проверить MAT v5 в Python через scipy.io','Найти компоненты связности графа через Python NetworkX']
        catalog=op('help',queries=cases)
        choices=[r.get('selection',{}) for r in catalog['results']]
        keys=[x.get('op') or x.get('name') or x.get('kind') for x in choices]
        show('choices',keys)
        assert keys[:3]==['table.diff','table.check','document.read']
        assert choices[3].get('op') is None and not choices[3].get('launch')
        # The lab shares resolved modules, not the whole live package catalog.
        mat=c.done(w,title='Проверить матрицу MAT v5',language='python',
            code='from scipy.io import loadmat\nimport networkx as nx\nq = loadmat("series.mat")["qty"]\nprint(q.sum(),nx.number_connected_components(nx.Graph([(1,2),(3,4)])))')
        accepted(mat)
        assert raw_text(mat).strip()=='42 2'
        result=dict(versions=versions,table_formats=['rows','csv','json','xlsx'],changed='K1',duplicate_rows=[2,3],
                    document_formats=['txt','md','docx'],query_sum=42,mat_sum=42,components=2,
                    operations=costs,routing=keys,validations=validations,created_environments=0,installations=0)
        if blender:
            selected=op('help',query='Проверить Blender bpy версию модуля и режим background в Python',project=os.path.abspath(blender))
            launch=selected['selection']['launch']
            assert launch['language']=='python' and Path(launch['project']).resolve()==Path(blender).resolve()
            assert Path(launch['interpreter']).is_file() and Path(launch['interpreter']).resolve().is_relative_to(Path(blender).resolve())
            r=c.done(w,title='Сверить подключение к проектному Blender',**launch,code='import sys\nsys.dont_write_bytecode=True\nimport bpy\nprint(bpy.app.version_string, int(bpy.app.background),sys.executable)')
            accepted(r)
            ver,background,executable=raw_text(r).strip().split(' ',2)
            assert background=='1' and Path(executable).samefile(launch['interpreter'])
            result['blender']=dict(version=ver,existing_interpreter=True,project=True)
        receipt('operations-61',result)
if __name__=='__main__':verify(*sys.argv[1:])
