"""Conformance examples for a misplaced, read-only Code Mode call. No generated code."""
import sys,json
from pathlib import Path
from harness133 import Audit,digest as sha,pack,root
sys.dont_write_bytecode=True
def main(phase):
 ver='134'
 assert __debug__ and phase in ('local','remote')
 key=phase+ver
 a=Audit(key,'scope-guide')
 code='await tools.mcp__native_js__js({title:"Прочитать список операций",op:"help"})'
 ops=[
  dict(title='Разобрать область видимости Code Mode',code=code),
  dict(title='Сохранить исходную ошибку',code=code,output_format='raw'),
  dict(title='Проверить дословный вид ошибки',code=code,output_format='raw_view'),
  dict(title='Не подменять ошибку другой переменной',code='nodeRepl.write(missingName133)'),
  dict(title='Проверить свой одноимённый объект',code='{const tools={mcp__native_js__js:()=>17}; nodeRepl.write(String(tools.mcp__native_js__js()))}'),
  dict(title='Использовать встроенный поиск непосредственно',op='help',inputs={'query':'Прочитать YAML в PowerShell'})]
 js="""const checks="""+pack(ops)+"""; const data=[];
 for(const q of checks){
  try{
   const r=await tools.mcp__native_js__js(q);
   const blocks=r.content.filter(x=>x.type==='text').map(x=>x.text);
   data.push({failed:!!r.isError,blocks:blocks.map(b=>b.slice(0,460)),name:r.structuredContent?.selection?.name});
  }catch(e){data.push({exception:String(e).slice(0,320)});}
 }
 text(JSON.stringify(data));"""
 with a.open(desktop=True):
  rows,calls=a.execute('Проследить передачу отказа отдельными форматами',js,errors=4)
  shell=a.log['shell']
  record=dict(version=a.log['version'],test=sha(Path(__file__)),inventory=a.log['inventory'],inference=False,rows=rows,
      statuses=[r['status']for r in calls],shell=shell,api=[(q['server'],q['tool'])for q in calls])
  with (a.attempt/'formats.json').open('x',encoding='utf8')as fp:json.dump(record,fp,ensure_ascii=False,indent=2)
  print(len(calls),shell,record['statuses'])
  for idx,v in enumerate(rows):print(idx,str(v)[:268])
  assert len(rows)==len(calls)==len(ops) and not shell and all(v['server']=='native_js'and v['tool']=='js'for v in calls)
  a.expect('error-shape',[True]*4+[False]*2,[v.get('failed')for v in rows])
  assert rows[1]['blocks']==['tools is not defined']
  assert len(rows[2]['blocks'])==2 and rows[2]['blocks'][-1].endswith('tools is not defined\n```')
  assert rows[3]['blocks'][0].endswith('missingName133 is not defined') and rows[4]['blocks'][0].endswith('\n17')
  assert 'powershell-yaml'in rows[5]['blocks'][0]
  msg=rows[0]['blocks'][0]
  assert 'tools is not defined'in msg and len(rows[0]['blocks'])==1
  a.expect('hint-present',ver=='134','внешней ячейке Code Mode'in msg)
 a.finish()
if __name__=='__main__':main(*sys.argv[1:])
