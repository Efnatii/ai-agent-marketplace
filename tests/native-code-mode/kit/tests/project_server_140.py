"""Full-access project test through the stock Windows App Server with no other profile available."""
import json,sys,tempfile
from pathlib import Path
from harness138 import Audit,check,digest,pack
def main(label,tag):
    audit=Audit(label,tag)
    audit.log['test']=digest(__file__)
    release,=(audit.installed/'native-releases').iterdir()
    stamp=(release/'flow.sha256').read_text('ascii').strip()
    with tempfile.TemporaryDirectory(dir=audit.work,prefix='two-projects-') as d:
        projects=[]
        name='native-project-conversion-140'
        for suffix,version in [('А','2.0.1'),('Б','7.0.3')]:
            project=Path(d)/('Проект '+suffix)
            mod=project/'node_modules'/name
            mod.mkdir(parents=True)
            (mod/'package.json').write_text(pack({'name':name,'version':version,'type':'module','main':'index.js'}),'utf8')
            (mod/'index.js').write_text('export function sample(){return "'+version+'"}','utf8')
            (project/'package.json').write_text(pack({'dependencies':{name:version}}),'utf8')
            projects.append(project)
        with audit.open(desktop=True):
            prompts=[dict(project=str(projects[i]),query=name,language=language) for i,language in [(0,'node'),(1,'typescript'),(0,'typescript'),(1,'node')]]
            prompts.extend([dict(project=False,query=name,language='node'),dict(project=str(Path(d)/'нет'),query=name,language='node')])
            source=r"""
const kit=await tools.mcp__native_js__js({title:'Сверить библиотеку Code Mode',op:'kit',output_format:'raw'});
const m=kit.structuredContent;
if(kit.isError||m.sha256!==STAMP||m.version!==VERSION)throw Error('wrong kit');
const flow=eval(m.script)(tools,{catalog:()=>ALL_TOOLS,resources:m.resources});
const prompts=PROMPTS, choices=await flow.choose(prompts);
if(choices[4].kind==='library'||choices[5].kind!=='manual')throw Error('project leak');
const results=[];
for (const i of [0,1,2,3,0,1]){
 const c=choices[i], want=['2.0.1','7.0.3'][i%2];
 const bun=prompts[i].language==='typescript', language=bun?'bun':'node';
 if(c.language!==language||c.name!==prompts[i].query||c.version!==want||c.launch.project!==prompts[i].project||
   (bun&&c.launch.source_type!=='typescript')) throw Error('wrong environment '+i);
 const code=bun?'{const version: string=(await import("native-project-conversion-140")).sample();console.log(version)}':'nodeRepl.write((await import("native-project-conversion-140")).sample())';
 const {reply}=await flow.auto(c,{[c.key]:{title:'Сверить версию в проекте '+(i%2+1)+' · '+language,code,version:want,...(bun&&{yield_after_ms:15000})}});
 const s=reply.structuredContent;
 results.push([i,language,String(s?.stdout?.text??s?.streams?.stdout?.text??reply.content[0].text).trim()]);
}
text(JSON.stringify(results));""".replace('PROMPTS',pack(prompts)).replace('STAMP',pack(stamp)).replace('VERSION',pack(audit.log['version']))
            observed,events=audit.execute('Разделить одноимённые импорты двух проектов',source)
            expected=[[i,'bun' if i in (1,2) else 'node',['2.0.1','7.0.3'][i%2]] for i in [0,1,2,3,0,1]]
            audit.expect('project-versions',expected,observed)
            args=[c['arguments'] for c in events]
            audit.expect('one-batch',1,sum(p.get('op')=='help' for p in args))
            audit.expect('six-project-executions',[True]*6,[v.get('project')==prompts[i]['project'] for v,i in zip([p for p in args if p.get('code')],[0,1,2,3,0,1],strict=True)])
    audit.finish()
if __name__=='__main__':main(*sys.argv[1:])
