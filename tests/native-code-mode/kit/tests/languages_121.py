"""Run requested supported languages. Missing optional binaries are reported, never counted as passed."""
from pathlib import Path
import json,sys,os,time,tempfile,hashlib,argparse,traceback
sys.dont_write_bytecode=True
N,=(Path(__file__).resolve().parents[1]/'plugins/native-code-mode/native-releases').glob('native-*')
sys.path.insert(0,str(N))
from native_lab import execute
from native_lab.languages import doctor,close_cs
programs={
'csharp':['int baseV=37;','baseV+(int)NativeValues["add"]','typo(12);','Console.WriteLine(baseV+5);'],
'c':['#include <stdio.h>\nint main(void){printf("%d\\n",6*7);return 0;}'],
'cpp':['#include <iostream>\nint main() { std::cout << 6*7 << std::endl; }'],
'rust':['fn main(){println!("{}", 21*2);}'],
'r':['cat(21*2,"\\n")'],
'lua':['print(7*6)'],
'wasm':['(module (func (export "main") (result i32) i32.const 7 i32.const 6 i32.mul))'],
'julia':['println(21*2)'],
'matlab':["fprintf('Native result %d\\n',21*2);"],
'octave':["fprintf('Native result %d\\n',21*2);"],
}
def main(p):
    ctx={'toolsRoot':str(p.root.absolute()),'policy':'lab','chat':'t','session':'s','op':'language'}
    detected=doctor(ctx)
    out={}
    for lang in p.names or programs.keys():
        t=time.perf_counter()
        rec=out[lang]={'status':'not-run','cases':[]}
        exe=(dict(x.split('=',1)for x in p.exe)).get(lang)
        if not detected['languages'][lang]['path'] and not exe:rec['status']='unavailable'
        else:
            try:
                for n,code in enumerate(programs[lang]):
                    opt=dict(seconds=140 if lang=='matlab'else 65,values={'add':5})
                    if exe:opt['executable']=exe
                    v=execute(dict(ctx,code=code,language=lang),opt)
                    good=bool('CS0103'in v['stderr']and v['exit_code']==1) if lang=='csharp'and n==2 else v['exit_code']==0 and ('42'in v['stdout']or lang=='csharp'and n==0)
                    rec['cases'].append({'code':code,'good':good,'exit':v['exit_code'],'output':v['stdout'][-320:],'stderr':v['stderr'][-390:],'pid':v.get('pid')})
                rec['status']='pass'if all(c['good']for c in rec['cases'])else'fail'
            except Exception:
                rec.update(status='fail',error=traceback.format_exc()[-520:])
            finally:
                if lang=='csharp':close_cs()
        rec['seconds']=round(time.perf_counter()-t,2)
        print(lang,rec['status'],rec['seconds'],'' if rec['status']!='fail'else str(rec)[-525:],flush=True)
        p.receipt.write_text(json.dumps(out,indent=2,ensure_ascii=False),'utf8')
    if any(a['status']=='fail'for a in out.values()):return 1
    return 0
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,required=True);parser.add_argument('--receipt',type=Path,required=True)
    parser.add_argument('--names',nargs='*')
    parser.add_argument('--exe',action='append',default=[])
    sys.exit(main(parser.parse_args()))
