import {readFile} from 'node:fs/promises'
import {join} from 'node:path'
import {pathToFileURL} from 'node:url'
const [dir,root,input]=process.argv.slice(2)
const {workbench}=await import(pathToFileURL(join(dir,'native-workbench.mjs')))
const cases=JSON.parse(await readFile(input,'utf8'))
const rows=[]
for(const [query,language,wanted]of cases){
 const {result}=await workbench({op:'help',title:'Оценить пригодность',inputs:{query,...(language&&{language})},output_format:'raw'},{packages:{root},auth:{}})
 const d=result.structuredContent
 const x=d?.selection
 const actual=x?.kind==='library'?x?.name:null
 rows.push([wanted,actual,x?.language??'-',d?.version,Boolean(result.isError)])
}
console.log(JSON.stringify(rows))
