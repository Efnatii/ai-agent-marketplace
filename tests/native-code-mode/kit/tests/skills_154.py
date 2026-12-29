"""Extract actual SKILL.md examples. check() is offline. examples() takes a Code Mode caller."""
import hashlib,json,re
from pathlib import Path
FENCES=r'\x60{3}(\w+)\s*\n([\s\S]*?)\x60{3}'
COMMANDS={
 'execution':'code_ref save_source job_id apply_patch selection',
 'find':'project selection.launch selection.file route',
 'install':'proposal manager:true .whl .tgz .nupkg',
 'env':'interpreter sys.executable nodeRepl.write',
 'mod':'Import-Module pathToFileURL code_ref',
 'link':'Promise.allSettled isError native_values $NativeValues',
 'settings':'native_settings({})',
 'read':'document.read inputs.pages issues no_cached_formula',
 'edit':'source_revision.ref job_id rerun history save_source',
 'jobs':'job_ids wait_ms wait_total_ms offset stream',
 'doctor':'doctor catalog flow.discover',
 'profile':'profile queued_ms after_dispatch_ms',
 'cost':'flow.profile input_tokens output_tokens cached_tokens',
 'optimize':'limit:0 pure:true flow.clear()',
 'query':'SELECT bind table.page',
 'compare':'table.diff audit key_audit issues',
 'index':'index.update index.search index.impact',
 'trace':'object.trace index.source document.verify',
 'recipe':'recipe.search recipe.parameters recipe.run recipe.test',
 'test':'recipe.test dependents:true',
 'resume':'recipe.resume snapshot.load run_id reused',
 'export':'save_source recipe.export recipe.import validate_only:true',
}
EXPLICIT=set('cost doctor export install link mod optimize profile resume settings test trace'.split())
def check(plugin):
    root=plugin/'skills'
    assert {p.name for p in root.iterdir()if p.is_dir()}=={'native-'+n for n in COMMANDS}
    guides={}
    for key,conditions in COMMANDS.items():
        name='native-'+key
        path=root/name/'SKILL.md'
        s=path.read_text('utf-8-sig')
        assert ('name: '+name) in s.split('---')[1].splitlines()
        assert all(c in s for c in conditions.split()),(name,[c for c in conditions.split() if c not in s])
        meta=path.parent/'agents/openai.yaml'
        explicit=meta.is_file() and bool(re.search('allow_implicit_invocation:\\s*false',meta.read_text('utf-8-sig')))
        assert explicit==(key in EXPLICIT),name
        refs=[]
        for item in re.findall(r'\]\(([^)]*)\)',s):
            link=item.split('#')[0]
            if not link or link.startswith(('https://','http://')):continue
            f=(path.parent/link).resolve()
            assert f.is_relative_to(plugin.resolve()) and f.is_file(),item
            refs.append(link)
        blocks=re.findall(FENCES,s)
        assert len(blocks)==int(key in ('read','recipe','query','compare'))
        if blocks and blocks[0][0]=='json':json.loads(blocks[0][1])
        guides[name]=dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),explicit=explicit,links=len(refs),
                          example=bool(blocks),required=conditions.split())
    rootguide=(root/'native-execution/SKILL.md').read_text('utf-8-sig')
    assert all('$native-'+n in rootguide for n in EXPLICIT)
    return guides

def examples(plugin,work,turn,select):
    """The given callback executes one independent task per cell, no model."""
    def pack(v):return json.dumps(v,separators=(',',':'),ensure_ascii=False)
    def example(name):
        data=(plugin/'skills'/('native-'+name)/'SKILL.md').read_text('utf-8-sig')
        return re.findall(FENCES,data)[0][1]
    initial='''// @exec: {"yield_time_ms": 60000}
if(typeof tools.tool_search==="function")await tools.tool_search({query:'native_js js language python powershell bun code script_path',limit:1});
'''
    raw=initial+'''async function request(payload){
 const call=arg=>tools.mcp__native_js__js({output_format:'raw',...arg});
 let r=await call(payload);
 while(r.structuredContent?.state==='running')r=await call({title:'Дождаться примера',job_id:r.structuredContent.job_id,wait_ms:15000});
 const value=r.structuredContent;
 if(r.isError||value?.exit_code)throw Error((value?.stderr?.text||r.content?.[0]?.text||'').slice(-330));
 if(value?.stdout?.truncated)throw Error("Truncated example");
 return value.job_id ? JSON.parse(value.stdout.text) : value;
}
'''
    for key in select:
        if key=='compare':
            prefix=initial+'const before=[{Код:"A",n:1},{Код:"A",n:2}],after=[{Код:"B",n:3}];\n'
            turn(key,prefix+example(key))
        elif key=='query':
            turn(key,raw+'const d=await request({title:"Сверить итог по параметру",...'+example(key)+'});text(JSON.stringify({rows:d.rows,total:d.total}));')
        elif key=='recipe':
            turn(key,raw+'const a='+example(key)+';\na.inputs.storage='+pack(work.as_posix())+''';
 const item=await request({title:'Сохранить рецепт подсчёта',...a});
 const result=await request({title:'Проверить встроенную сумму',op:'recipe.test',inputs:{storage:a.inputs.storage,ref:a.inputs.name,dependents:true}});
 const params={items:[{qty:3},{qty:4}]};
 const run=await request({title:'Проверить на других количествах',op:'recipe.run',inputs:{storage:a.inputs.storage,ref:a.inputs.name,params}});
 text(JSON.stringify({ok:result.ok,tests:result.tests[0].tests,answer:run.value,hash:result.tests[0].hash===item.hash}));''')
        elif key=='read':
            turn(key,raw+'const d=await request('+example(key)+''');
 const s=d.records.map(x=>x.text).join(' ');
 text(JSON.stringify({n:d.total_pages,pages:d.pages,zero:s.includes("X0")&&s.includes("0"),target:s.includes("ELEVEN"),count:d.records.length,preview:s.slice(0,95)}));''')
        else:raise ValueError(key)
if __name__=='__main__':
    assert __debug__
    print(len(check(Path(__file__).resolve().parents[1]/'plugins/native-code-mode')),'skills')
