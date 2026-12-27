import {readFile, readdir} from 'node:fs/promises'
import {resolve, join} from 'node:path'
import {homedir} from 'node:os'
import {fileURLToPath, pathToFileURL} from 'node:url'
const dir=resolve(process.argv[2]??fileURLToPath(new URL('../plugins/native-code-mode',import.meta.url)),'native-releases')
const [engine]=await readdir(dir)
const {workbench}=await import(pathToFileURL(join(dir,engine,'native-workbench.mjs')))
const {taskPlan}=(await readdir(join(dir,engine))).includes('native-task-choices.mjs')?await import(pathToFileURL(join(dir,engine,'native-task-choices.mjs'))):{taskPlan:()=>({scope:new Map})}
const packages={root:resolve(process.argv[4]??join(process.env.CODEX_HOME||join(homedir(),'.codex'),'packages','native'))}
const out=[]
const queries=JSON.parse(await readFile(process.argv[3]??new URL('real-intents-133.json',import.meta.url),'utf8'))
for (const [query,wanted,language] of queries){
 const inputs={query,...(language?{language}:{})}
 const v=await workbench({op:'help',title:'Подобрать подходящее средство',inputs,output_format:'raw'},{packages,auth:{}})
 const {structuredContent:d,isError,content}=v.result
 if(isError) throw Error(content?.[0]?.text)
 const s=d.selection
 const found=s?.name??s?.op??s?.language??'-'
 out.push({query,language,wanted,found,scope:[...taskPlan(query,language).scope.keys()].slice(0,4),type:s?.kind,version:s?.version,lang:s?.language,ok:wanted.split('|').includes(found)})
}
console.log(JSON.stringify({engine,rows:out}))
