"""Exercise actual Native operation dispatch, scoped persistence and rendering contracts in a disposable workspace."""
from pathlib import Path
import sys,tempfile,json,hashlib,os,base64,io,importlib.metadata
sys.dont_write_bytecode=True
here=Path(__file__).resolve().parents[1]
root=Path(sys.argv[1])if len(sys.argv)>1 else here/'plugins/native-code-mode'
engine,=(root/'native-releases').iterdir()
sys.path.insert(0,str(engine))
import native_lab as lab
assert Path(lab.__file__).parent==engine/'native_lab'and __debug__
sha=lambda b:hashlib.sha256(b).hexdigest()
rows=[]
def check(key,title,refs,fn):
    if len(sys.argv)>3 and key[0]not in sys.argv[3]:return
    row=dict(id=key,label=title,refs=refs)
    try:
        row['result']=fn();row['ok']=True
    except Exception as e:
        row['ok']=False;row['error']=type(e).__name__+' '+str(e)[:130]
    rows.append(row)
def equal(actual,want):
    assert actual==want,(actual,want)
    return actual
def denied(fn):
    try:fn()
    except (ValueError,KeyError,TypeError):return True
    raise AssertionError('missing rejection')
with tempfile.TemporaryDirectory(prefix='native53-bounds-')as scratch:
    d=Path(scratch).resolve(strict=True)
    assert d.parent!=d and not d.is_symlink()
    ctx=dict(root=str(d/'one'),policy='s1',session='unit',chat='test',call='one',kernel='first')
    def op(k,**p):return lab.execute(dict(ctx,op=k),p)
    def observe(a,label='q',stop=False,space=None,keys=None):
        k='snapshot.unwatch'if stop else 'snapshot.watch'
        c=dict(ctx,op=k,root=str(d/a))
        return lab._snapshot_watch(c,dict(name=label,keys=keys or ['n'],space=space or {}),variables)
    variables={'n':1}
    def initial():
        q=op('object.put',name='zero',value={'a':0})
        inf=op('object.info',ref=q['ref'])
        assert inf['ref']==q['ref']and sha(Path(inf['path']).read_bytes())==q['ref']['hash']
        return {'version':inf['ref']['version'],'verified':True}
    check('O1','Сверить ссылку объекта с реальным содержимым',[14,16],initial)
    def calc():
        p=dict(name='lines',key='id',formulas={'cost':'qty*price'},sums=['cost'])
        v=op('calc.update',**p,source=[dict(id='A',qty=0,price=1),dict(id='B',qty=3,price=14)])
        page=op('calc.page',name='lines',version=v['version'],start=1,limit=1)
        equal([page['next'],page['total'],page['rows'][0]['id'],str(page['rows'][0]['cost'])],[None,2,'B','42'])
        w=op('calc.update',**p,if_version=v['version'],changes=[dict(id='B',qty=4,price=14)])
        equal([w['totals']['cost'],w['calculated_rows']],['56',1])
        denied(lambda:op('calc.page',name='lines',version=v['version'],start=1))
        return {'first':v['totals']['cost'],'next':w['totals']['cost'],'staleRefused':True}
    check('O2','Старая страница после частичного пересчёта отклонена',[12,13],calc)
    def watches():
        lab._WATCH.clear()
        variables['n']=1
        a=observe('first')
        b=observe('second')
        variables['n']=2
        assert not lab._watch_tick(variables)
        def head(k):
            return lab.execute(dict(ctx,op='object.info',root=str(d/k)),{'ref':'q'})['ref']['version']
        equal([head('first'),head('second')],[2,2])
        equal(observe('first',stop=True)['stopped'],True)
        variables['n']=3
        assert not lab._watch_tick(variables)
        equal([head('first'),head('second')],[2,3])
        equal(observe('first',stop=True)['stopped'],False)
        equal(observe('second',stop=True)['stopped'],True)
        return [head('first'),head('second')]
    check('W1','Два хранилища, одно имя, остановка только первого наблюдения',[22,24,25],watches)
    def spaces():
        lab._WATCH.clear()
        variants=[{'scope':'task','key':'public-example-only-value-'+k,'id':'test'}for k in ('A','B')]
        a,b=variants
        for s in variants:observe('shared','lines',space=s)
        equal(observe('shared','lines',stop=True,space={**a,'key':a['key']+'x'})['stopped'],False)
        assert len(lab._WATCH)==2
        for s in variants:equal(observe('shared','lines',stop=True,space=s)['stopped'],True)
        assert not lab._WATCH
        return {'isolated':2}
    check('W2','Одинаковые имена в разных областях, чужая остановка не проходит',[24,25,77],spaces)
    def continuity():
        lab._WATCH.clear()
        variables['n']=True
        equal(observe('retained','switch')['version'],1)
        denied(lambda:observe('retained','switch',keys=['missing']))
        variables['n']=False
        assert not lab._watch_tick(variables)
        assert not lab._watch_tick(variables)
        obj=lab.execute(dict(ctx,op='snapshot.load',root=str(d/'retained')),{'ref':{'name':'switch','version':2}})
        equal(obj['values']['n'],False)
        equal(observe('retained','switch',stop=True)['stopped'],True)
        assert not lab._WATCH
        return {'value':False,'version':2}
    check('W3','Сбой смены привязки сохраняет прежнее наблюдение и логическое значение',[23,24,25],continuity)
    lab._WATCH.clear()
    def kinds():
        from native_lab.views import KINDS,report
        import pymupdf as pdf
        from PIL import Image
        doc=pdf.open()
        doc.new_page().insert_text((72,84),'QF1 = 42')
        doc.save(str(d/'a.pdf'));doc.close()
        for i in range(2):Image.new('RGB',(32,16),(i*255,0,0)).save(d/f'{i}.png')
        data={'table':[{'count':0},{'count':2}],'sql':{'rows':[{'q':1}],'plan':'one'},'json':{'x':[None,False,0]},
            'gallery':[str(d/'0.png'),str(d/'1.png')],'pdf':dict(path=str(d/'a.pdf'),query='QF1'),
            'diff':{'before':'a','after':'b'},'error':{'message':'absent','exit':1},
            'timeline':{'trace':[{'id':'a','start':0,'ms':1.2}]},'mesh':{'vertices':[[1,2,3],[0,1,0],[1,0,0]],'faces':[[0,1,2]]},
            'trace':{'chain':['A','C']},'source':{'focus':False,'quote':'R1'}}
        equal(sorted(data),sorted(KINDS))
        receipts={}
        for kind,value in data.items():
            row=op('view',kind=kind,data=value,title=kind)
            rec=report(row)
            assert row['kind']==rec['kind']==kind and rec['bytes']>0
            dat=row['data']
            if kind=='gallery':
                equal(rec['images'],2)
                for img in dat['images']:
                    with Image.open(io.BytesIO(base64.b64decode(img['uri'].split(',')[1])))as im:equal(im.size,(32,16))
            elif kind=='pdf':equal([rec['hits'],rec['page'],len(dat['boxes'])],[1,1,1])
            elif kind=='mesh':equal([dat['total'],dat['sampled']],[1,False])
            elif kind=='timeline':equal(rec['events'],1)
            elif kind in ('table','sql'):equal(dat['rows'],value if type(value)is list else value['rows'])
            else:equal(dat,value)
            receipts[kind]=rec['bytes']
        for kind,p in [('gallery',[]),('timeline',[{'start':-1,'ms':0}]),('mesh',{'vertices':[[0,1,2]],'faces':[[0,1,2]]}),('pdf',dict(path=str(d/'a.pdf'),hash='0'*64))]:
            denied(lambda:op('view',kind=kind,data=p))
        return {'formats':receipts,'rejected':4,'packages':{k:importlib.metadata.version(k)for k in ('pymupdf','Pillow')}}
    check('V1','Все форматы данных представления и четыре повреждённых входа',[46,*range(132,142),199],kinds)
out=dict(version=lab.VERSION,test=sha(Path(__file__).read_bytes()),module=sha(Path(lab.__file__).read_bytes()),rows=rows)
if len(sys.argv)>2:
    with Path(sys.argv[2]).open('x',encoding='utf8')as f:json.dump(out,f,ensure_ascii=False,indent=2)
print(json.dumps([(x['id'],x.get('error','ok'))for x in rows],ensure_ascii=False))
assert rows and all(x['ok']for x in rows)
