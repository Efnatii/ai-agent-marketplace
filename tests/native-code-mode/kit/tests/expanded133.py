"""Route complete task descriptions to the newly installed packages, with and without explicit runtimes."""
import sys,re
sys.dont_write_bytecode=True
from harness133 import Audit,load,digest,root,pack,check
from new_packages130 import make_dist,details

def main(label,added,tag='methods-main'):
    check(__debug__ and re.fullmatch(r'unknown-main|added-[a-f0-9]{12}',added),'An existing fixture is required')
    a=Audit(label,tag)
    trace=a.folder/added/'progress.json'
    source=load(trace)
    check(source['accepted'] and source['unchanged'] and not source['shell'] and
          source['inventory']==a.log['inventory'] and source['version']==a.log['version'],'Package provenance')
    installed={r['key'][5:]:r['observed'] for r in source['rows'] if r['key'].startswith('warm-')}
    cases=root/'tests/tasks-132.json'
    queries=load(cases)
    a.log.update(test=digest(__file__),queries=digest(cases),source=digest(trace))
    items=make_dist(a.attempt/'fixtures',added)
    branches={}
    expected={}
    for lang,name,file,q,src,result in items:
        check(installed[lang]==[lang,name,'1.0.0','metadata'],'Package names changed')
        check(all(name not in r['query']for r in queries),'Name hints are forbidden')
        args=details(lang,'{'+src+'}' if lang in ('node','bun')else src,q)
        args.pop('language',None)
        key=lang+'/'+name
        branches[key]={**args,'version':'1.0.0'}
        expected[lang]=[key,result]
    engine,=(a.installed/'native-releases').iterdir()
    stamp=(engine/'flow.sha256').read_text('ascii').strip()
    check(len(queries)==8,'Eight queries required')
    with a.open(desktop=True):
        for n,key in enumerate(['explicit','implicit']):
            rows=[r for r in queries if r['languageSpecified']==(n==0)]
            check(len(rows)==len(expected) and set(x['lang']for x in rows)==set(expected),'Language coverage')
            js="""const kit=await tools.mcp__native_js__js({op:'kit',output_format:'raw',title:'Получить диспетчер Native'});
            const m=kit.structuredContent;
            if(kit.isError||m?.sha256!=="""+pack(stamp)+"""||m.version!=="""+pack(a.log['version'])+""")throw Error('Unexpected kit');
            const flow=eval(m.script)(tools,{catalog:()=>ALL_TOOLS,resources:m.resources});
            const questions="""+pack([r['query']for r in rows])+""",branches="""+pack(branches)+""";
            const outcomes=await Promise.allSettled(questions.map(async query=>{
              const {choice,reply}=await flow.auto(query,branches);
              if(reply.isError)throw Error('Branch failed: '+choice.key);
              const s=reply.structuredContent;
              return [choice.key,String(s?.stdout?.text??s?.streams?.stdout?.text??reply.content[0].text).trim()];
            }));
            text(JSON.stringify(outcomes.map(x=>x.status==='fulfilled'?x.value:String(x.reason).slice(0,170))));"""
            actual,events=a.execute(['Выбрать установленные средства в заданных языках','Выбрать среды по содержанию задания'][n],js)
            a.expect('computed-'+key,[expected[r['lang']]for r in rows],actual)
            a.expect('calls-'+key,4,sum(bool(v['arguments'].get('code'))for v in events))
            a.expect('search-'+key,sorted(r['query']for r in rows),sorted(v['arguments']['inputs']['query']for v in events if v['arguments'].get('op')=='help'))
            check(all(float(item[1])==r['expected']for item,r in zip(actual,rows)),'Independent check of the result')
    a.finish()
if __name__=='__main__':main(*sys.argv[1:])
