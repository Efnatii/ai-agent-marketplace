"""Exercise the public js route, including edits and real script files."""
import sys, json, uuid
sys.dont_write_bytecode=True
import bench as b
from pilot import get
from four import LANG
def controls(c,check):
    uid=uuid.uuid4().hex[:12]
    marker='(строка «данные» \\ " '+uid+' \n )'
    def invoke(payload,fmt='raw'):
        r,_=c.call(payload,fmt)
        return r
    def refuses(payload,word):
        r,_=c.call(payload,'raw',False)
        assert r.get('isError') and word in b.content(r),(word,b.content(r)[:250])
        return r
    def meta():
        return invoke(dict(values='list'))['structuredContent']['values']
    def show(ref):
        return invoke(dict(edit=dict(action='show',ref=ref)))['structuredContent']
    schema=next(t['inputSchema']['properties'] for t in c.spec if t['name']=='js')
    assert {'inputs','load_versions','load_values','if_version','edit','code_ref'}<=schema.keys()
    check('published schema with parameter fields',tools=len(c.spec),bytes=len(b.encode(schema)))
    for name,opts,src in LANG:
        ref=name+'-'+uid
        q=dict(code=src,session_id='slot',code_ref=ref,inputs={'n':41,'unused':marker},**opts)
        r=invoke(q)
        s=r['structuredContent']
        assert get(r)=='42' and s['source_revision']['version']==1
        assert marker not in b.encode(r).decode() and uid not in str(s.get('transfer'))
        assert [x['name'] for x in s['transfer']['supplied']]==['n','unused']
        again=dict(edit={'action':'rerun','ref':ref})
        refuses(dict(**again,inputs={'n':1}),'unused')
        r=invoke(dict(**again,inputs={'n':42,'unused':marker}))
        assert get(r)=='43' and r['structuredContent']['source_revision']==s['source_revision']
        a=show(ref)
        assert a['code']==src and a['input_keys']==['n','unused'] and marker not in str(a)
        hist=invoke(dict(edit=dict(action='history',ref=ref)))['structuredContent']['items']
        assert len(hist)==1 and hist[0]['ref']==ref and hist[0]['version']==1
        check('inline + rerun + show + history / '+name)
    assert meta()==[]
    # A string is data, including the literal characters that would terminate a string.
    complex_value={'строка':marker,'no':None,'mask':[True,False,0,1.5,['x']], 'iso':'2025-01-02T03:04:05Z'}
    merge=[('python',{'language':'python'},'native_send(native_values["packet"])'),
           ('node',{},'nativeSend(nativeValues.packet)'),
           ('bun',{'language':'bun'},'nativeSend(nativeValues.packet)'),
           ('powershell',{'language':'powershell'},"$NativeExport=$NativeValues['packet']")]
    for tag,opt,src in merge:
        key='via-'+tag
        r=invoke(dict(code=src,inputs={'packet':complex_value},save_as=key,**opt))
        assert marker not in str(r)
        v=r['structuredContent']['transfer']['saved']['version']
        qq=b.py('import json\nprint(json.dumps(native_values["'+key+'"],ensure_ascii=False))',load_versions={key:v})
        r=invoke(qq)
        assert json.loads(get(r))==complex_value,(tag,get(r)[:70])
        assert r['structuredContent']['transfer']['loaded'][0]['version']==v
        check('typed JSON -> snapshot -> Python / '+tag)
    for name,ext,src in [
        ('python','py','print(native_values["n"]+1)'),
        ('node','mjs','console.log(globalThis.nativeValues.n+1)'),
        ('powershell','ps1',"[Console]::WriteLine([int]$NativeValues['n']+1)"),
        ('bun','ts','console.log((nativeValues.n as number)+1)')]:
        path=b.WORK/('input116.'+ext)
        if not path.exists():path.write_text(src,'utf-8')
        assert path.read_text('utf-8')==src
        for x in (71,72):
            f=dict(script_path=str(path),session_id='script',inputs={'n':x},yield_after_ms=15000)
            if name!='node':f['language']=name
            r,_=c.call(f,check=False)
            if r.get('isError') and name=='powershell':
                d=r['structuredContent']
                assert d['exit_code']==1 and d['diagnostic']['code']=='powershell_registry_access'
                assert d['diagnostic']['message'] in b.content(r) and d['streams']['stderr']['bytes']>0
                check('restricted .ps1 reports registry denial',executed=False,diagnostic=d['diagnostic']['code'])
                break
            assert get(r)==str(x+1), (name,get(r)[:70])
        else:check('script_path with fresh input / '+name)
    snapshot=invoke(b.py("native_send(10)",save_as="invoice"))['structuredContent']['transfer']['saved']
    first=dict(invoice=snapshot['version'])
    ref='invoice-'+uid
    src='print(native_values["invoice"]*native_values["factor"])'
    assert get(invoke(b.py(src,code_ref=ref,inputs={'factor':3},load_versions=first)))=='30'
    check('snapshot with direct multiplier')
    def repeated(version,factor,**kw):
        return dict(edit={'action':'rerun','ref':ref},load_versions=version,inputs={'factor':factor},**kw)
    updated=invoke(b.py("native_send(13)",save_as='invoice',if_version=first['invoice']))
    current=dict(invoice=updated['structuredContent']['transfer']['saved']['version'])
    refuses(repeated(first,2),'текущая')
    refuses(dict(edit={'action':'rerun','ref':ref},inputs={'factor':2},load_values=['invoice']),'load_versions')
    assert get(invoke(repeated(current,6)))=='78'
    check('reject stale and missing pins and resume with confirmed version')
    next_ref='next-'+uid
    edit=dict(edit=dict(ref=ref,changes=[dict(start=1,text='print(native_values["invoice"]+native_values["factor"])')]),
        code_ref=next_ref,inputs={'factor':17},load_versions=first)
    refuses(edit,'текущая')
    assert get(invoke(dict(edit,load_versions=current)))=='30'
    assert show(next_ref)['version']==2
    check('refused edit preserves head, valid edit creates v2')
    r=invoke(dict(edit=dict(ref=next_ref,action='rollback',run=True),inputs={'factor':6},load_versions=current))
    assert get(r)=='78'
    check('rollback with fresh bindings')
    for fmt in ['raw','report','raw_view']:
        r=invoke(repeated(current,4),fmt)
        flat=b.content(r)
        assert ('52' in (get(r) if fmt=='raw' else flat)),(fmt,flat[:110])
        if fmt=='report':assert 'повтор без изменений' in flat and src not in flat and src in str(r['_meta'])
        if fmt=='raw_view':assert any(src in v.get('text','') for v in r['content'])
        check('same source and result / '+fmt)
    pre=invoke(b.py("guard=42",'noeffects'))
    for invalid,expect in [({'inputs':{}},'inputs'),({'inputs':{'bad key':1}},'inputs'),
         ({'inputs':{'a':'a'*160000,'b':'b'*120000}},'256'),
         ({'inputs':{'invoice':2},'load_values':['invoice']},'совпадений'),
         ({'inputs':{'abc':0},'mode':'detached'},'session'),
         ({'load_versions':{'invoice':0}},'положительные'),
         ({'load_versions':first},'текущая')]:
        refuses(b.py("guard=-1",'noeffects',**invalid),expect)
    assert get(invoke(b.py('print(guard)','noeffects')))=='42'
    check('seven rejected launches have no side effects')
    r=invoke(b.py("import time\ntime.sleep(0.08)\nprint(native_values['n']+1)",'brief',inputs={'n':6},yield_after_ms=0))
    d=r['structuredContent']
    assert d['state']=='running',d.get('state')
    wait=invoke(dict(job_id=d['job_id'],wait_ms=12000))
    assert get(wait)=='7' and wait['structuredContent']['transfer']['supplied'][0]['name']=='n'
    check('background receipt + later wait')
    ids=[c.send('tools/call',b.submit_args(repeated(current,i,session_id=('slot','brief')[i%2])))for i in range(1,11)]
    outputs=[get(q)for q,_ in c.many(ids)]
    assert outputs==[str(13*i)for i in range(1,11)],outputs
    check('parallel reruns of one ref with ten independent values')
    assert get(invoke(b.py("print(len(native_values))")))=='0'
    check('next unparameterized call starts without stale values')
    return ref, current
