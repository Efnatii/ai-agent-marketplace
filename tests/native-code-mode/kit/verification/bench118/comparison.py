"""Paired measurements of real local Native stdio transactions. Synthetic data, no provider."""
import os,sys,sqlite3,time,hashlib,base64,uuid,json,shutil,platform,traceback
from pathlib import Path
sys.dont_write_bytecode=True
import bench as b
import mapped
from pilot import get,model,want,price

N=4096
VECTOR=[(i*9917+73)%34033-17000 for i in range(N)]
SIZE=131073
OUTPUT=(bytes(range(256))*(SIZE//256+1))[:SIZE]
CHECK=b.sha(OUTPUT)
SCRIPTS={
    'python':'print(sum(native_values["v"]))',
    'node':'nodeRepl.write(String(nativeValues.v.reduce((total,x)=>total+x,0)))',
    'bun':'console.log(nativeValues.v.reduce((total: number,x: number)=>total+x,0))',
    'powershell':'$t=0L;foreach($n in $NativeValues["v"]){$t+=$n};[Console]::WriteLine($t)'
}
def invoke(lang,code,**kw):
    if lang!='node':kw['language']=lang
    if lang=='bun':kw['source_type']='typescript'
    return dict(code=code,session_id='bench',**kw)
class Lane:
    def __init__(self,c,modern):
        self.c=c
        self.modern=modern
        self.cases={}
        self.moves=[]
    def call(self,a):
        r,w=self.c.call(a,check=False)
        self.moves.append(w)
        if r.get('isError'):raise ValueError(b.content(r)[:210])
        data=r.get('structuredContent')or{}
        if data.get('state')in ('stopping','running','cancelled','failed','timed_out'):
            raise RuntimeError((data['state'],data.get('exit_code')))
        return r
    def take(self,key,fn,expected):
        self.moves=[]
        start=b.tick()
        actual=fn()
        elapsed=b.ms(start)
        assert actual==expected,(key,str(actual)[:165],str(expected)[:100])
        assert key not in self.cases and self.moves
        self.cases[key]=dict(ms=elapsed,calls=len(self.moves),request=sum(q['request']for q in self.moves),
              response=sum(q['response']for q in self.moves),rpc_ms=round(sum(q['ms']for q in self.moves),4),
              digest=b.sha(b.encode(actual)))
    def register(self):
        a=({'values':'put','inputs':{'v':VECTOR}}if self.modern else invoke('python','native_send(native_values["data"])',
                inputs={'data':VECTOR},save_as='v'))
        d=self.call(a)['structuredContent']
        info=d['saved'][0] if self.modern else d['transfer']['saved']
        self.pin=info['version']
        assert self.pin>0
        return [info['name'],info['type'],info['bytes']]
    def folded(self,lang):
        ref='sum'+lang
        q=invoke(lang,SCRIPTS[lang],code_ref=ref,load_versions={'v':self.pin})
        def redo():return get(self.call(dict(edit={'action':'rerun','ref':ref},load_versions={'v':self.pin})))
        self.take('full_'+lang,lambda:get(self.call(q)),str(sum(VECTOR)))
        self.take('repeat_'+lang,lambda:[redo()for i in range(4)],[str(sum(VECTOR))]*4)
    def sections(self):
        data=[]
        for i,start in enumerate((177,902,2510,3093)):
            code=SCRIPTS['powershell']
            if self.modern:
                fields=dict(load_parts={'v':{'name':'v','version':self.pin,'start':start,'count':32}})
            else:
                fields=dict(load_versions={'v':self.pin},inputs={'lo':start})
                code='$k=[int]$NativeValues["lo"];'+code.replace('$NativeValues["v"]','$NativeValues["v"][$k..($k+31)]')
            if i==0:fields.update(invoke('powershell',code,code_ref='subset'))
            else:fields.update(edit={'action':'rerun','ref':'subset'})
            data.append(int(get(self.call(fields))))
        return data
    def alternating(self):
        rows=[]
        for i in range(3,12):
            q=dict(edit={'action':'rerun','ref':'f'+str(i%3)},inputs={'rows':price(i)})
            rows.append(get(self.call(q)))
        return rows
    def byteflow(self):
        r=self.call(invoke('python','import sys\nsys.stdout.buffer.write((bytes(range(256))*513)[:131073])'))['structuredContent']
        assert r['streams']['stdout']['sha256']==CHECK
        if self.modern:
            u=self.call(dict(job_id=r['job_id'],values='capture',stream='stdout',save_as='payload'))['structuredContent']
            assert u['source']['sha256']==CHECK and u['source']['bytes']==SIZE
            self.binary=dict(load_versions=u['versions'])
            code='import hashlib\nprint(hashlib.sha256(native_values["payload"]).hexdigest())'
        else:
            ids=[]
            for offset in range(0,SIZE,32768):
                ids.append(self.c.send('tools/call',b.submit_args(dict(job_id=r['job_id'],offset=offset,stream='stdout',preview=False))))
            raw=bytearray()
            for response,w in self.c.many(ids):
                self.moves.append(w)
                entry,=[x for x in response['content']if x['type']=='resource_link'and x['name']=='stdout']
                page=json.loads(base64.b64decode(entry['uri'].split(';base64,')[1],validate=True))
                assert page['offset']==len(raw)and page['sha256']==CHECK and page['bytes']==SIZE
                raw.extend(base64.b64decode(page['base64'],validate=True))
                assert page['next_offset']==(None if len(raw)==SIZE else len(raw))
            assert raw==OUTPUT
            # In the old arm also save the reconstructed bytes in this
            # calculation. Repeats then use pinned inputs in both versions.
            code='import hashlib,base64\nz=base64.b64decode(native_values["encoded"],validate=True)\nnative_send(z)\nprint(hashlib.sha256(z).hexdigest())'
            r=self.call(invoke('python',code,code_ref='digest',inputs={'encoded':base64.b64encode(raw).decode()},save_as='payload'))
            self.binary={'load_versions':{'payload':r['structuredContent']['transfer']['saved']['version']}}
            return get(r)
        return get(self.call(invoke('python',code,code_ref='digest',**self.binary)))
    def again(self):
        code='import hashlib\nprint(hashlib.sha256(native_values["payload"]).hexdigest())'
        first=self.call(invoke('python',code,code_ref='reuseBytes',**self.binary))
        return [get(first)]+[get(self.call(dict(edit={'action':'rerun','ref':'reuseBytes'},**self.binary)))for i in range(2)]
    def operate(self,warm):
        if warm:
            for lang,code in SCRIPTS.items():
                assert get(self.call(invoke(lang,code,inputs={'v':[40,2]})))=='42'
        self.take('short',lambda:get(self.call(invoke('python','print(42)'))),'42')
        self.take('register',self.register,['v','a',len(b.encode({'t':'a','v':[{'t':'i','v':str(i)}for i in VECTOR]}))])
        for lang in SCRIPTS:self.folded(lang)
        self.take('subset',self.sections,[sum(VECTOR[i:i+32])for i in (177,902,2510,3093)])
        self.take('binary',self.byteflow,CHECK)
        self.take('binary_rerun',self.again,[CHECK]*3)
        for i in range(3):
            n=510+i*25
            assert get(self.call(invoke('python',model(n),code_ref='f'+str(i),inputs={'rows':price(i)})))==want(price(i),n)
        self.take('alternate',self.alternating,[want(price(i),510+i%3*25)for i in range(3,12)])
        return self.cases
def main(label,base,candidate,count,seedlabel='seed'):
    assert __debug__ and label.isalnum()and seedlabel.isalnum()and 1<=count<=30
    cases={'old':Path(base).resolve(strict=True),'new':Path(candidate).resolve(strict=True)}
    target=b.B/('paired-'+label+'.json')
    assert not target.exists()
    b.HOME=b.B/'compare-home'
    b.WORK=b.B/'verify-calculations'
    for root in (b.HOME,b.WORK):
        assert root.resolve()==root and root.parent==b.B
        root.mkdir(exist_ok=True)
    src=b.B/('history-seed-'+seedlabel+'.sqlite')
    receipt=b.js(b.B/('history-'+seedlabel+'.json'))
    assert receipt['ok']and receipt['seed']['n']==2048 and receipt['expires']>time.time()*1000+1800000
    assert src.resolve()==src and mapped.digest(src)==receipt['sha256']
    node=Path(b.prepare())
    targetDB=b.HOME/'code-mode/native-tmp/retained-code-v1.sqlite'
    assert targetDB.resolve()==targetDB and targetDB.is_relative_to(b.HOME)
    targetDB.parent.mkdir(parents=True,exist_ok=True)
    report=dict(mode='Native standalone MCP',transport='stdio',model=None,provider=None,fixture=receipt['sha256'],
        label=label,n=count,vector=b.sha(b.encode(VECTOR)),binary=CHECK,node=mapped.digest(node),platform=platform.machine(),
        python=platform.python_version(),source=mapped.digest(Path(__file__)),inventory={},engines={},rows=[],ok=False)
    for key,root in cases.items():
        inventory=root.parents[1]/'inventory.json'
        load=b.js(inventory)
        assert len(load)>=90
        for k,v in load.items():
            if k.startswith('plugins/native-code-mode/'):assert mapped.digest(root/k.split('/',2)[2])==v,k
        report['inventory'][key]=mapped.digest(inventory)
        report['engines'][key]=next((root/'native-releases').iterdir()).name
    def checkpoint():
        dest=target.with_suffix('.partial')
        dest.write_bytes(b.encode(report))
        dest.replace(target)
    with mapped.runtime()as bun:
        report['bun']=bun
        for i in range(count):
            warm=i%2==1
            order=['old','new']if i%4 in (0,3)else['new','old']
            row=dict(i=i,order=order,warm=warm)
            report['rows'].append(row)
            for each in order:
                b.P=cases[each]
                b.E=next((b.P/'native-releases').iterdir())
                try:
                    assert not list(targetDB.parent.glob(targetDB.name+'-*'))
                    assert not targetDB.exists() or targetDB.stat().st_nlink==1
                    shutil.copyfile(src,targetDB)
                    assert mapped.digest(targetDB)==receipt['sha256']
                    with b.Client()as c:
                        channel=dict(startup=b.ms(c.start),init=c.init,tools=c.tools,schema=len(b.encode(c.spec)))
                        row[each]=channel
                        lane=Lane(c,each=='new')
                        channel['measurements']=lane.cases
                        lane.operate(warm)
                    with sqlite3.connect(targetDB.as_uri()+'?mode=ro',uri=True)as db:
                        channel['total']=db.execute('select count(*) from source_versions').fetchone()[0]
                        assert channel['total']==2048
                    db.close()
                except Exception as error:
                    row[each]={'failure':type(error).__name__,'at':len(locals().get('lane',{}).cases)if 'lane'in locals()else None}
                    checkpoint()
                    traceback.print_exc(limit=5)
                    if count<3:raise
                checkpoint()
            print(i,'warm'if warm else'cold',*(round(sum(x['ms']for x in row[k].get('measurements',{}).values()))for k in ['old','new']),flush=True)
    assert all('failure'not in r[k]for r in report['rows']for k in cases)
    for r in report['rows']:
        a,beta=(r[k]['measurements']for k in cases)
        assert len(a)==len(beta)==14 and all(a[k]['digest']==beta[k]['digest']for k in a)
    report['ok']=True
    checkpoint()
if __name__=='__main__':main(*sys.argv[1:4],int(sys.argv[4]),*sys.argv[5:])
