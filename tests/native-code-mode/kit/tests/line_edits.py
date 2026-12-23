"""Exercise line editing on the real MCP server. Fixtures contain only synthetic data."""
from session_client import Client,BASE,pack,content,compact,digest
from pathlib import Path
import argparse, json, time, traceback, hashlib
KEY='native-execution/revision'
cases=[
 ('python','python',None,'# Итог заказа\nprices = [100, 200, 300]\ndiscount = 0.10\ntotal = sum(prices) * discount\nprint(f"{total:.2f}")',
  [{'start':4,'text':'total = sum(prices) * (1 - discount)'}],'540.00'),
 ('node',None,None,'{\n  const unit = 21;\n  const count = 0;\n  const sum = unit + count;\n  nodeRepl.write(String(sum));\n}',
  [{'start':3,'end':4,'text':'  const count = 2;\n  const sum = unit * count;'}],'42'),
 ('powershell','powershell',None,'# Вывод отчёта\n$Unit = 21\n$Count = 3\n[Console]::WriteLine($Unit * $Count)',
  [{'start':3,'text':'$Count = 2'}],'42'),
 ('powershell_crlf','powershell',None,'# Проверка CRLF\r\n$Сумма = 7\r\n[Console]::WriteLine($Сумма)',
  [{'start':2,'text':'$Сумма = 42'}],'42'),
 ('typescript','bun','typescript','{\n  const base: number = 14;\n  const sum: number = base * 0;\n  console.log(sum);\n}',
  [{'start':3,'text':'  const sum: number = base * 3;'}],'42'),
 ('bun','bun','javascript','{\n  const base = 21;\n  const number = 0;\n  console.log(base + number);\n}',
  [{'start':4,'text':'  console.log(base * number);'},{'start':3,'text':'  const number = 2;'}],'42'),
 ('multiline','python',None,'label = """Внутри многострочной строки\nif true: return 100\nКонец"""\nprint(label.splitlines()[1])',
  [{'start':2,'text':'for value in [1, 2]: pass'}],'for value in [1, 2]: pass'),
 ('empty-row','python',None,'v = [12, 30]\n# лишняя строка\nprint(sum(v))',
  [{'start':2,'text':None}],'42'),
 ('insert','python',None,'print(total_for_insert)',
  [{'start':1,'end':0,'text':'total_for_insert = 42'}],'42'),
 ('escape','python',None,'label = "previous"\nprint(label)',
  [{'start':1,'text':'label = "<img src=x onerror=alert(1)> & </span>"'}],'<img src=x onerror=alert(1)> & </span>'),
 ('long-source','python',None,'# Итог\n'+'\n'.join('# Строка %03d. Проверяем переносы.'%i for i in range(210))+'\nprint(0)',
  [{'start':212,'text':'print(42)'}],'42'),
]
def snapshot(p,data):
 p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def normalized(r):
 v=compact(r)
 return (v['stdout'] or v['text']).strip()
def run(options):
 assert __debug__
 out=options.out
 out.mkdir(exist_ok=False,parents=True)
 trace={'test':digest(Path(__file__)),'cases':[],'failures':[]}
 plugin=options.plugin
 trace['server']=digest(plugin/'agent.mjs')
 trace['engine']=next((plugin/'native-releases').iterdir()).name
 def measure(tag,fn):
  start=time.perf_counter()
  try:
   body=fn()
   trace['cases'].append(dict(case=tag,ms=round((time.perf_counter()-start)*1000,2),**(body or {})))
  except Exception as ex:
   trace['failures'].append(dict(case=tag,message=str(ex)[:300],where=traceback.format_exc()[-420:]))
  snapshot(out/'results.json',trace)
 def connect():return Client(options.home,options.workspace,plugin/'agent.mjs')
 def verify(r,passed=True):
  assert bool(r.get('isError'))!=passed,compact(r)
  return r
 with connect() as c:
  props=c.tools['js']['inputSchema']['properties']
  assert 'code_ref' in props and 'edit' in props and 'language' in props
  trace['schema']=hashlib.sha256(pack(props).encode()).hexdigest()
  def call(params,passed=True,client=c):
   r=client.call(**params)
   if (r.get('structuredContent') or {}).get('state')=='running':r=client.until(r)
   return verify(r,passed)
  def save(name,params,r,expected=None):
   snapshot(out/(name+'.json'),dict(input=params,result=r,expected=expected))
  def example(row,fmt):
   tag,lang,kind,code,changes,expected=row
   parent=tag+'_'+fmt
   ref=parent+'_2'
   params=dict(title='Проверить исходный расчёт',code=code,code_ref=parent,output_format='raw')
   if lang:params.update(language=lang,yield_after_ms=12000)
   # The missing assignment must really be absent on *each* first attempt.
   if tag=='insert':params['session_id']='insert_'+fmt
   if kind:params.update(source_type=kind)
   first=call(params,tag!='insert')
   save(parent+'-base',params,first)
   assert first['_meta'][KEY]['ref']==parent
   patch={'ref':parent,'changes':changes}
   args=dict(title='Исправить итог расчёта',edit=patch,code_ref=ref,output_format=fmt)
   if lang:args['yield_after_ms']=12000
   result=call(args)
   save(parent,args,result,expected)
   rev=result['_meta'][KEY]
   assert rev['ref']==ref and rev['parent']==parent and rev['version']==2,rev.keys()
   if fmt=='report' and tag=='long-source':
    text=content(result)
    assert 'print(42)' in text and 'Строка 000' not in text and 'diff' in text and len(text)<1200,text[:400]
    assert 'Строка 000' in rev['code']
   if fmt=='raw':
    assert normalized(result)==expected,compact(result)
    assert result['structuredContent']['source_revision']['ref']==ref
   else:
    assert expected in content(result) or expected in pack(result.get('_meta',{})),compact(result)
   view=call({'edit':{'action':'show','ref':ref},'output_format':'raw','title':'Проверить текст версии'})
   data=view['structuredContent']
   lines=code.splitlines()
   for change in sorted(changes,key=lambda item:-item['start']):
    lines[change['start']-1:change.get('end',change['start'])]=change['text'].split('\n') if change['text'] is not None else []
   sep='\r\n' if '\r\n' in code else '\n'
   assert data['code']==sep.join(lines),data['code'][:120]
   return {'ref':ref,'language':rev['language'],'source_bytes':len(data['code'].encode()),'patch_bytes':len(pack(patch).encode()),'outcome':expected}
  for key in ('raw','report','raw_view'):
   for row in cases:
    measure(row[0]+'-'+key,lambda:example(row,key))
  def failure():
   bad=dict(title='Проверить ошибку исходной ячейки',code='x =\nprint(x)',language='python',output_format='raw',yield_after_ms=10000)
   original=call(bad,False)
   save('error',bad,original)
   ref=original['_meta'][KEY]['ref']
   items=call({'title':'Найти сохранённые версии','edit':{'action':'history'},'output_format':'raw'})['structuredContent']['items']
   assert items[0]['ref']==ref and items[0]['title']==bad['title']
   fixed=dict(edit=dict(ref=ref,changes=[dict(start=1,text='x = 42')]),output_format='raw',title='Исправить синтаксис',code_ref='fixed')
   r=call(fixed)
   save('fixed',fixed,r,'42')
   assert normalized(r)=='42'
   assert call(dict(edit=dict(action='show',ref=ref),output_format='raw'))['structuredContent']['code']==bad['code']
  measure('automatic-after-syntax-error',failure)
  def warning():
   params=dict(title='Проверить предупреждение',language='python',code='import warnings\nwarnings.warn("test-warning")\nprint(42)',code_ref='warn',output_format='raw',yield_after_ms=12000)
   old=call(params)
   assert 'test-warning' in compact(old)['stderr'],compact(old)
   params=dict(title='Исправить причину предупреждения',edit=dict(ref='warn',changes=[dict(start=1,end=2,text=None)]),output_format='raw')
   r=call(params)
   save('warning-fix',params,r,'42')
   assert normalized(r)=='42' and not compact(r)['stderr']
  measure('warning',warning)
  def protect():
   first=call(dict(language='python',code='count_edits = 0',code_ref='counter',title='Запомнить счётчик',output_format='raw',yield_after_ms=10000))
   assert not compact(first)['stdout']
   args=dict(title='Увеличить счётчик один раз',edit={'ref':'counter','changes':[{'start':1,'text':'count_edits += 1\nprint(count_edits)'}]},output_format='raw',yield_after_ms=8000)
   ids=[c.invoke(args)for _ in range(3)]
   replies=[c.wait(i)for i in ids]
   ok=[v for v in replies if not v.get('isError')]
   assert len(ok)==1 and normalized(ok[0])=='1',[compact(v)for v in replies]
   assert sum('изменилась' in content(v)for v in replies)==2
   ref=ok[0]['structuredContent']['source_revision']['ref']
   fork=dict(edit=dict(action='fork',ref=ref),code_ref='fork1',output_format='raw')
   f=call(fork)
   assert f['structuredContent']['parent']==ref
   back=dict(edit=dict(action='rollback',ref=ref),code_ref='back1',output_format='raw')
   rb=call(back)
   save('rollback',back,rb)
   save('fork',fork,f)
   assert rb['structuredContent']['version']==3
   assert normalized(c.run('python','print(count_edits)'))=='1'
   assert normalized(call(dict(edit=dict(action='rerun',ref='fork1'),output_format='raw')))=='2'
   assert normalized(c.run('python','print(count_edits)'))=='2'
   show=dict(edit=dict(action='show',ref='python_raw_2'),output_format='report',title='Показать изменение без запуска')
   save('show',show,call(show))
   part=dict(edit=dict(action='show',ref='python_raw_2',start=2,end=4),output_format='raw',title='Показать выбранные строки')
   save('slice',part,call(part))
   assert normalized(call(dict(edit=dict(action='rerun',ref='python_raw_2'),output_format='raw',mode='isolated')))=='540.00'
   with connect() as sibling:
    denial=call(dict(edit=dict(action='show',ref=ref),output_format='raw'),False,sibling)
    assert 'недоступна' in content(denial)
   return {'winners':len(ok),'rejected':len(replies)-len(ok),'state':2}
  measure('parallel-immutable-and-isolated',protect)
  def longRunning():
   call(dict(language='python',code='import time\ntime.sleep(0.1)\nprint(0)',output_format='raw',code_ref='slow1',yield_after_ms=6000))
   args=dict(title='Проверить правку в фоне',edit=dict(ref='slow1',changes=[dict(start=2,end=3,text='time.sleep(0.65)\nprint(42)')]),code_ref='slow2',output_format='raw',yield_after_ms=15)
   a=c.call(**args)
   assert a['structuredContent']['state']=='running' and a['_meta'][KEY]['ref']=='slow2',compact(a)
   save('background',args,a)
   b=c.until(a)
   assert normalized(b)=='42',compact(b)
  measure('background',longRunning)
  def markers():
   for arg in ({'changes':[{'start':0,'text':'evil'}]},{'changes':[{'start':2,'end':3,'text':None},{'start':3,'text':'evil'}]},
        {'changes':[{'start':20,'text':'x'}]},{'action':'bypass'},{'action':'show','run':True}):
    r=call(dict(edit=dict(ref='counter',**arg),output_format='raw'),False)
    assert 'не выполнялся' in content(r),content(r)
   for key in ('job_id','values','language','script_path','code'):
    call(dict(edit={'action':'rerun','ref':'counter'},**{key:'123'}),False)
   assert normalized(c.run('python','print(count_edits)'))=='2'
  measure('mixed-invalid',markers)
  def recover_big_line():
   big='s = "'+'я'*31000+'"'
   bad=call(dict(language='python',code=big+'\nprint(42)',code_ref='oversize',output_format='raw'),False)
   assert '12000' in content(bad),content(bad)[:120]
   params=dict(title='Сократить ошибочную строку',edit=dict(ref='oversize',changes=[dict(start=1,text='s = "x"')]),code_ref='smaller')
   r=call(params)
   v=r['_meta'][KEY]
   assert v['lazy'] and 'code' not in v and '42' in content(r)
   token=dict(key=v['key'],revision=True,source_ref='smaller')
   seen=c.call('native_view_wave',**token)
   material=seen['_meta'][KEY]
   assert material['hunks'][0]['remove']==[big] and material['code']=='s = "x"\nprint(42)'
   assert c.call('native_view_wave',**dict(token,source_ref='oversize')).get('isError')
   assert c.call('native_view_wave',**dict(token,start=2,end=2)).get('isError')
   assert len(pack(r).encode())<65536 and 'viewSecret' not in pack(seen)
   return dict(removed_bytes=len(big.encode()),bytes=len(pack(r).encode()),source='same-scope-only')
  measure('large-error-corrected',recover_big_line)
 trace['ok']=not trace['failures']
 snapshot(out/'results.json',trace)
 print('Завершено',len(trace['cases']),'отказов',len(trace['failures']))
 for item in trace['failures'][:5]:print(item['case'],item['message'][:120])
 if trace['failures']: raise SystemExit(1)

if __name__=='__main__':
 p=argparse.ArgumentParser()
 for k in ['home','workspace','out']:p.add_argument(k,type=Path)
 p.add_argument('--plugin',type=Path,default=BASE/'plugins/native-code-mode')
 run(p.parse_args())
