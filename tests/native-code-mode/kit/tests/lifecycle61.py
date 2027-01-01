"""Same profiles as USB-free offline CLI tests. Writes only inside a new test workspace."""
import sys,hashlib,json,tempfile
from pathlib import Path
sys.dont_write_bytecode=True
from live61 import Host,unique,accepted,raw_text,receipt

def verify(home):
    with tempfile.TemporaryDirectory(dir=Path(home).resolve().parent) as folder, Host(home,work=folder) as c:
        mine,other=c.chat(),c.chat()
        def request(**kw):
            return c.done(mine,**kw)
        root=Path(folder)
        code='from pathlib import Path\nwith Path("effect.txt").open("a") as f: f.write("1")\nprint(6*2)'
        protected=root/'existing.py'
        protected.write_bytes(b'# protected file\r\n')
        conflict=request(language='python',code=code,save_source=protected.name,code_ref='keep61')
        raw=conflict.get('structuredContent',{})
        assert conflict.get('isError') and raw.get('source_file',{}).get('state')=='conflict',str(conflict)[:300]
        assert protected.read_bytes()==b'# protected file\r\n' and (root/'effect.txt').read_bytes()==b'1'
        assert raw['state']=='completed' and raw['exit_code']==0
        ref=raw['source_revision']['ref']
        # Make the parent a plain file. The export is refused by the actual filesystem.
        refused=request(edit=dict(action='export',ref=ref),save_source='existing.py/inside.py')
        assert refused.get('isError') and refused['structuredContent']['source_file']['state']=='failed'
        dest=root/'parts.py'
        ok=accepted(request(edit=dict(action='export',ref=ref),save_source=dest.name))
        assert ok['source_file']['state']=='created' and dest.read_bytes()==code.encode()
        assert (root/'effect.txt').read_bytes()==b'1'
        fixed=request(edit=dict(ref=ref,changes=[dict(start=3,end=3,expected='print(6*2)',text='print(6*3)')]),
                        save_source=dest.name,title='Изменить норму в сохранённом расчёте')
        info=accepted(fixed)
        assert info['source_file']['state']=='updated' and dest.read_text('utf8').endswith('print(6*3)')
        assert raw_text(fixed).strip()=='18'
        changed=info['source_revision']['ref']
        outdated=request(edit=dict(ref=ref,changes=[dict(start=3,end=3,text='print(2)')]))
        assert outdated.get('isError')
        original=accepted(request(edit=dict(action='show',ref=ref)))
        assert 'print(6*2)' in json.dumps(original)
        missing=accepted(request(edit=dict(action='history',ref='lost61',query='норму')))
        assert missing['recovery']['reason']=='unknown' and changed in {x['ref'] for x in missing['items']}
        assert (root/'effect.txt').read_bytes()==b'11'
        manual=request(language='python',script_path='parts.py')
        accepted(manual)
        assert raw_text(manual).strip()=='18' and (root/'effect.txt').read_bytes()==b'111'
        # Save a versioned value, clear only the interpreter that produced it.
        a=accepted(request(language='python',code='x61 = 51\nnative_send({"qty":x61,"tag":"Щит","rows":[None,0,False]})',save_as='quantity61'))
        key=a['transfer']['saved']
        fields=dict(load_versions={key['name']:key['version']})
        reset=c.wait(c.request(mine,dict(language='python'),tool='exec_session_reset'))
        accepted(reset)
        proof=request(language='python',code='assert "x61" not in globals()\nprint(native_values["quantity61"]["qty"])',**fields)
        accepted(proof)
        assert raw_text(proof).strip()=='51'
        peer=c.done(other,language='node',code='nodeRepl.write(nativeValues.quantity61.qty)',**fields)
        assert peer.get('isError') and 'Щит' not in str(peer)
        result=request(language='node',code='nodeRepl.write(JSON.stringify(nativeValues.quantity61))',**fields)
        accepted(result)
        assert json.loads(raw_text(result))=={'qty':51,'tag':'Щит','rows':[None,0,False]}
        stale=request(language='python',code='print(10)',load_versions={'quantity61':key['version']+1})
        assert stale.get('isError')
        receipt('lifecycle-61',dict(preserved_existing=True,execution_on_conflict=1,export_executions=0,
                invalid_destination_refused=True,edit_result=18,file_result=18,conflict_rejected=True,
                prior_version_available=True,lost_ref_recovered=True,reset_value=51,foreign_refused=True,
                wrong_version_refused=True,artifact_sha256=hashlib.sha256(dest.read_bytes()).hexdigest()))
if __name__=='__main__':verify(sys.argv[1])
