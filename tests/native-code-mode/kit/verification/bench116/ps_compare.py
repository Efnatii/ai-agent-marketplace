"""Run identical files via a read-only MCP agent profile. Do not alter registry policy."""
import sys
sys.dont_write_bytecode=True
import bench as b
from pathlib import Path
from mapped import digest
from streams import receive
def checks(version,parameters=False):
    result=[]
    with b.Client()as c:
        for kind,code in [('constant','[Console]::WriteLine(72)'),('input',"[Console]::WriteLine([int]$NativeValues['n']+1)")]:
            f=b.WORK/('ps-compare-'+kind+'.ps1')
            if not f.is_file():f.write_text(code,'utf-8')
            assert f.read_text('utf-8')==code
            fields=dict(language='powershell',session_id='script',script_path=str(f))
            if parameters and kind=='input':fields.update(inputs={'n':71})
            r,w=c.call(fields,check=False)
            d=r['structuredContent']
            diag=d.get('diagnostic',{}).get('code')
            if r.get('isError'):
                assert diag=='powershell_registry_access' and d['exit_code']==1 and d['diagnostic']['message'] in b.content(r)
                err,_=receive(c,d,'stderr')
                assert len(err)>0
            else:
                assert d['exit_code']==0 and not diag
                assert d['stdout']['text'].strip()==('72' if kind=='constant' or parameters else '1')
            result.append(dict(script=kind,sha=digest(f),exit=d['exit_code'],diagnostic=diag))
        r,w=c.call(dict(code='[Console]::WriteLine(72)',language='powershell',session_id='script'))
        assert r['structuredContent']['stdout']['text'].strip()=='72'
        return dict(engine=b.E.name,version=version,files=result,inline=72)
if __name__=='__main__':
    label=sys.argv[1]
    p=b.P
    trials=[]
    for index,x in enumerate([Path(sys.argv[2]),p]):
        b.P=x;b.E=next((x/'native-releases').iterdir())
        trials.append(checks('1.0.15' if index==0 else 'candidate',bool(index)))
    assert trials[0]['files']==trials[1]['files']
    b.save('ps-'+label,trials)
    print([(x['engine'],x['inline'],[(f['script'],f['exit'],f['diagnostic'])for f in x['files']])for x in trials])
