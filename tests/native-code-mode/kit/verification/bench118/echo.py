"""Record packet sizes only. Assert exact retrieval of all prepared sources."""
import json,sys
sys.dont_write_bytecode=True
import bench as b
from mapped import runtime,digest
from pilot import get
def probe(c,track,new):
    for name,src in [('python','print(native_values["i"]+3)\n#'+'p'*5500),
                     ('powershell','[Console]::WriteLine([int]$NativeValues["i"]+3)\n#'+'s'*5500),
                     ('node','nodeRepl.write(String(nativeValues.i+3));\n//'+'n'*5500),
                     ('bun','console.log(nativeValues.i+3);\n//'+'b'*5500)]:
        params={'language':name}if name!='node'else {}
        key='t'+name
        for i in range(2):
            a=dict(params,code=src,code_ref=key)if not i else dict(edit={'ref':key,'action':'rerun'})
            r,m=c.call(dict(a,inputs={'i':i}))
            assert get(r)==str(3+i)
            assert r['structuredContent']['source_revision']['ref']==key
            info=r['_meta']['native-execution/revision']
            size={k:len(b.encode(u)) for k,u in r['_meta'].items()}
            if i==0:print("fields",list(r["_meta"].get("native-execution/raw",{})),list(info))
            track.append(dict(lang=name,action='rerun'if i else'create',areas=size,packet=m))
            print(name,i,m['response'],size)
            if new:
                assert info['reload']=='edit.show' and len(b.encode(info))<500 and info['ref']==key
                assert src.splitlines()[1][:500] not in str(r)
        q,m=c.call({'edit':{'action':'show','ref':key}})
        d=q['structuredContent']
        assert d['code']==src and d['ref']==key and d['version']==1
        track[-1]['verified']=b.sha(src.encode())
if __name__=='__main__':
    name=sys.argv[1]
    assert name.isalnum() and __debug__
    target=b.B/('echo-'+name+'.json')
    b.HOME=b.B/'echo-home'
    b.WORK=b.B/'echo-data'
    assert not target.exists()
    receipts=[]
    if len(sys.argv)>2:
        b.P=b.Path(sys.argv[2])
        b.E=next((b.P/'native-releases').iterdir())
    with runtime(),b.Client()as c:
        probe(c,receipts,len(sys.argv)==2)
    target.write_bytes(b.encode(dict(source=digest(b.Path(__file__)),engine=b.E.name,rows=receipts,ok=True)))
