"""Check a pinned, reusable JavaScript baseline through the MCP protocol itself."""
import sys,os,hashlib,json
from pathlib import Path
sys.dont_write_bytecode = True
a = Path(globals().get('__file__','<inline>')).resolve()
kit = a.parents[1] if a.name == 'common153.py' else Path.cwd() / 'Native-Code-Mode'
sys.path.insert(0,str(kit / 'tests'))
from session_client import Client, digest, content, pack


def inspect(handle, stage, overlay):
    folder = handle.home / 'packages/native'
    data = {}
    wanted = stage != 'withdrawn'
    for lang in ('node','bun'):
        row = handle.run(title='Найти денежную арифметику и CSV',catalog={
            'language':lang,'queries':['decimal.js','papaparse'],'limit':4})
        sets = row.get('structuredContent',{}).get('results',[])
        assert len(sets)==2, str(content(row))[:240]
        for item, key in zip(sets,['decimal.js','papaparse']):
            hit = [v for v in item['items'] if v['name']==key]
            private = overlay and key=='decimal.js' and lang=='bun'
            assert len(hit)==int(wanted or private), (lang,key,hit)
            if hit:
                version = hit[0]['version']
                assert hit[0].get('shared',False) is not private,(lang,key,hit)
                assert (version=='91.0.0')==private
                data[lang+'-'+key] = version
    if not wanted:
        return data
    for lang in ['node','bun']:
        for mode in ['session','isolated']:
            out = 'nodeRepl.write' if lang=='node' and mode=='session' else 'console.log'
            private=lang=='bun' and overlay
            code="""{
 const {default:csv}=await import("papaparse");
 const {Decimal}=await import("decimal.js");
 const fields=csv.parse('a,b\\n"hi,there",1',{header:true}).data;
 const value=new Decimal("19.995").toFixed(2);
 """+out+"""(JSON.stringify([value,fields[0].a,fields[0].b]));
}"""
            resp=handle.until(handle.call(language=lang,code=code,output_format='raw',mode=mode,title='Проверить расчёт '+lang+' · '+mode))
            report=resp.get('structuredContent',{})
            body=report.get('stdout',{}).get('text') or content(resp)
            if resp.get('isError') or report.get('exit_code') not in (None,0):
                raise RuntimeError((lang,mode,str(report.get('stderr') or body)[-380:]))
            values=json.loads(body)
            assert values==['private' if private else '20.00','hi,there','1'],(lang,mode,values)
            data[lang+'-'+mode]=values
    return data


def main():
    home,work,dest=map(Path,sys.argv[1:4])
    stage=sys.argv[4]
    assert stage in ('installed','overlay','withdrawn')
    assert __debug__ and not dest.exists() and work.resolve()==work and home.resolve()==home
    assert not (home/'auth.json').exists() and not work.is_relative_to(home)
    plugin=kit / 'plugins/native-code-mode'
    engine, = (plugin/'native-releases').iterdir()
    with Client(home,work,plugin/'agent.mjs')as app:
        rec = inspect(app,stage,stage in ('overlay','withdrawn'))
        proof = dict(stage=stage, results=rec, version=app.run(op='help',inputs={'query':'PowerShell Get-Content'})['structuredContent']['version'],
                     signatures={n:digest(engine/n) for n in ['native-startup.mjs','native-package-layout.mjs','native-package-catalog.mjs','native-node-modules.mjs','native-bun-imports.mjs']})
    with dest.open('x',encoding='utf8')as out:
        json.dump(proof,out)
    print(rec)

if __name__=='__main__':
    main()
