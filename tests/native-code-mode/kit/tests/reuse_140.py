"""Run via a fresh workspace-read-v1 agent, never the user's desktop profile."""
import hashlib, json, re, sys, time, uuid
from pathlib import Path
from session_client import Client, content, digest

def live(home, directory, plugin, report):
    assert __debug__ and not (home/'auth.json').exists()
    engine,=(plugin/'native-releases').iterdir()
    tests=[]
    prefix='test_'+uuid.uuid4().hex[:10]
    def observe(label,answer,expected=None,error=False):
        data=answer.get('structuredContent') or {}
        text=(data.get('stdout') or {}).get('text') or content(answer)
        text=re.sub(r'\x1b\[[0-9;]*m','',text).strip()
        ok=bool(answer.get('isError'))==error and (expected is None or expected==text)
        tests.append(dict(check=label,passed=ok,result=text[:130],source=bool(data.get('source_revision'))))
        print(label,'ok' if ok else 'FAIL '+repr(text[:130]),flush=True)
        return data
    try:
        with Client(home,directory,plugin/'agent.mjs') as client:
            def act(**args):
                res=client.run(**args)
                return client.until(res)
            def add(label,expected=None,error=False,**args):
                return observe(label,act(**args),expected,error)
            def replay(ref,**kw):
                return dict(edit={'ref':prefix+ref,'action':'rerun'},**kw)
            add('init','outer',lang='bun',code='globalThis.attempts140=0;console.log("outer");')
            add('typescript','42/1',lang='bun',source_type='typescript',code_ref=prefix+'ts',
                code='const parts140: number[] = [13, 29];\nconsole.log(parts140.reduce((a,b)=>a+b)+"/"+(++globalThis.attempts140)); // end')
            add('same session','42/2',**replay('ts'))
            add('still shared','42/3',**replay('ts'))
            add('no lost state','13/3',lang='bun',code='console.log(parts140[0]+"/"+globalThis.attempts140);')
            add('javascript','4',lang='bun',code_ref=prefix+'js',code='let tag140 = "4"; console.log(tag140);')
            add('same JS','4',**replay('js'))
            add('other session','4',session_id='other',**replay('js'))
            add('new binding','4',lang='bun',session_id='other',code='console.log(tag140);')
            add('no silent recovery',error=True,lang='bun',code='const parts140 = [100,101];')
            add('no replay of failures',error=True,lang='bun',code_ref=prefix+'throws',
                code='const before140 = ++globalThis.attempts140;throw new SyntaxError("has already been declared")')
            add('no duplicate effects','4',lang='bun',code='console.log(String(globalThis.attempts140))')
            add('explicit failure',error=True,**replay('throws'))
            add('one effect','5',lang='bun',code='console.log(String(globalThis.attempts140))')
            add('fresh inputs','16',lang='bun',source_type='typescript',code_ref=prefix+'param',
                code='const scale140: number = nativeValues.factor;\nconsole.log(String(scale140*4));',inputs={'factor':4})
            add('changed inputs','36',**replay('param',inputs={'factor':9}))
            add('no inherited values',error=True,**replay('param'))
            add('async binding','5',lang='bun',source_type='typescript',code_ref=prefix+'await',
                code='const delayed140: number = await Promise.resolve(5);\nconsole.log(String(delayed140))')
            add('async binding reused','5',**replay('await'))
            add('static import','y',lang='bun',source_type='typescript',code_ref=prefix+'import',
                code='import { basename as last140 } from "node:path";\nconsole.log(last140("x/y"))')
            add('static import reused','y',**replay('import'))
            for language,bad,line in [
                ('python','raise ValueError("probe")','print("ok")'),
                ('powershell','throw "probe"','[Console]::WriteLine("ok")'),
                ('bun','throw Error("probe")','console.log("ok")'),
                ('node','throw Error("probe")','nodeRepl.write("ok")')
            ]:
                d=add(language+' failed source',lang=language if language!='node' else None,code=bad,error=True)
                ref=d.get('source_revision',{}).get('ref')
                valid=bool(re.fullmatch(r'src-[a-f0-9]{20}',ref or ''))
                tests.append(dict(check=language+' automatic receipt',passed=valid))
                if valid:
                    add(language+' one-line repair','ok',edit={'ref':ref,'changes':[{'start':1,'text':line}]})
                result=add(language+' original success','ok',lang=language if language!='node' else None,code=line)
                tests.append(dict(check=language+' no unrequested success metadata',passed='source_revision' not in result))
    finally:
        rec=dict(engine=engine.name,file=digest(Path(__file__)),policy='workspace-read-v1',rows=tests,
                 count=len(tests),passed=sum(r['passed'] for r in tests))
        report.write_text(json.dumps(rec,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    assert rec['count']==41 and rec['passed']==41, [(i['check'],i.get('result')) for i in tests if not i['passed']]
    print('PASS',rec['count'])

if __name__=='__main__':
    live(*(Path(s).resolve() for s in sys.argv[1:]))

