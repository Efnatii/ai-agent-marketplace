"""Create new test-only Codex conversations through a real App Server. Offline fixture, no inference."""
from pathlib import Path
import os,sys,tomllib,json,hashlib,re
sys.dont_write_bytecode=True
from local_host import local_host,pack,sha,short_id
from visual_cases import scenes,cell
from line_edits import cases
ROOT=Path(__file__).resolve().parents[1]
KEY='native-execution/revision'
def read(f):return json.loads(f.read_bytes())
def workflows():
 examples={}
 for tag,language,source_type,code,changes,want in cases:
  if tag not in ('python','node','typescript','powershell','powershell_crlf','bun','multiline','long-source','empty-row','insert'):continue
  lang={'python':'Python','node':'Node.js','typescript':'TypeScript','powershell':'PowerShell','powershell_crlf':'PowerShell CRLF','bun':'Bun','multiline':'Многострочный текст','long-source':'Длинный расчёт','empty-row':'Удаление строки','insert':'Вставка строки'}[tag]
  base=dict(title='Рассчитать исходный результат',code=code,code_ref='до',output_format='raw')
  if language:base.update(language=language,yield_after_ms=15000)
  if source_type:base['source_type']=source_type
  intent={'node':'Исправить количество и формулу','python':'Вычесть скидку из суммы','typescript':'Умножить на три','powershell_crlf':'Поправить переменную с CRLF','powershell':'Исправить число упаковок','bun':'Проверить две замены','empty-row':'Удалить лишнюю строку','insert':'Добавить объявление в начало','multiline':'Заменить текст внутри строки','long-source':'Исправить последнюю строку'}
  edit=dict(title=intent[tag],edit=dict(ref='до',changes=changes),code_ref='после')
  if language:edit['yield_after_ms']=15000
  if tag=='node':edit['output_format']='raw_view'
  if tag=='typescript':edit['output_format']='raw'
  examples['edit-'+tag]=(lang+' · Проверка правки',[cell(base),cell(edit)])
 base=dict(title='Вычислить исходную сумму',code_ref='база',language='python',code='amount = 21\nprint(amount)',yield_after_ms=15000)
 patch=dict(title='Удвоить сумму',edit=dict(ref='база',changes=[dict(start=2,text='print(amount * 2)')]),code_ref='двойная',yield_after_ms=15000)
 another=dict(title='Создать ветку',edit=dict(ref='база',action='fork',changes=[dict(start=1,text='amount = 7')]),code_ref='ветка')
 rollback=dict(title='Восстановить первую формулу',edit=dict(ref='двойная',action='rollback'),code_ref='возврат')
 retry=dict(title='Запустить ветку в чистом сеансе',edit=dict(ref='ветка',action='rerun'),session_id='alternate',yield_after_ms=15000)
 history=dict(title='Сверить версии расчёта',edit=dict(action='history'))
 view=dict(title='Проверить вторую строку',edit=dict(ref='двойная',action='show',start=2))
 examples.update({
  'edit-branch':('Создать вариант и вернуть исходный код',[cell(base),cell(patch),cell(another,rollback),cell(retry)]),
  'edit-history':('Открыть историю версий',[cell(base),cell(patch),cell(history)]),
  'edit-show':('Показать только вторую строку',[cell(base),cell(patch),cell(view)]),
  'edit-error':('Исправить деление на ноль',[cell({**base,'code':'amount = 84\nprint(amount / 0)'}),cell({**patch,'edit':dict(ref='база',changes=[dict(start=2,text='print(amount / 2)')])})]),
  'edit-conflict':('Защитить новую версию при одновременной правке',[cell(base),cell(patch,{**patch,'code_ref':'тройная','edit':dict(ref='база',changes=[dict(start=2,text='print(amount * 3)')]),'title':'Утроить сумму'})])
 })
 return examples
def seed(d,tag,names):
 assert __debug__ and d==d.resolve() and d.name=='desktop-plugin' and d.parent.name=='work' and re.fullmatch('v[0-9]+',tag)
 codex=d/'codex';work=d/'Задания'
 assert codex.resolve()==codex and work.resolve()==work and not (codex/'auth.json').exists()
 conf=tomllib.loads((codex/'config.toml').read_text('utf-8-sig'))
 assert conf['model_provider']=='fixture' and conf['model_providers']['fixture']['base_url']=='http://127.0.0.1:9/v1'
 assert conf['sandbox_mode']=='read-only' and conf['approval_policy']=='never'
 info=read(d/'desktop-profile.json')
 assert Path(info['codexHome'])==codex and sha((ROOT/'inventory.json').read_bytes())==info['archiveSHA256']
 state=read(codex/'code-mode/native-plugin/current.json')
 assert state['active'] and state['sourceHash']==info['archiveSHA256']
 assert Path(state['installed']).resolve().is_relative_to(codex/'plugins/cache/native-local/native-code-mode')
 dataset=d/'audit'
 assert dataset.resolve()==dataset
 dataset.mkdir(exist_ok=True)
 index=d/'targets.json'
 assert index.resolve()==index
 catalog=read(index)if index.exists()else {}
 original=index.read_bytes() if index.exists()else b''
 scenarios={**scenes(),**workflows()}
 if names==['edits']:names=list(workflows())
 if names==['standard']:names=list(scenes())
 assert all(n in scenarios for n in names) and len(set(names))==len(names)
 with local_host(Path(info['cliExecutable']),codex,work,d/f'seed-{short_id()}.log')as(app,mock):
  for n in names:
   title,inputs=scenarios[n]
   name=tag+'-'+n
   title='1.0.11 · '+('' if tag=='v111' else tag[1:]+' · ')+title
   unique=sha([info['archiveSHA256'],title,inputs])
   if name in catalog:
    assert catalog[name]['fingerprint']==unique and read(d/catalog[name]['proof'])['thread']==catalog[name]['thread']
    continue
   t=app.start()
   assert t['sandbox']['type']=='readOnly' and t['approvalPolicy']=='never'
   tid=t['thread']['id']
   tool=next(v for v in app.catalog(tid)if v['name']=='native_js')['tools']['js']
   assert 'edit' in tool['inputSchema']['properties'] and tool['title']=='Native'
   offset=len(mock.requests)
   replies,items=app.turn(tid,inputs,name=title)
   calls=[i for i in items if i['type']=='mcpToolCall']
   assert calls and all(i['server']=='native_js' for i in calls)
   assert not any('Script failed'in pack(r) for r in replies),str(replies)[:270]
   widgets=sum(bool((op.get('result')or{}).get('_meta',{}).get('ui'))for op in calls)
   statuses=[op['status'] for op in calls]
   record=dict(name=name,title=title,thread=tid,source=t['thread']['source'],fingerprint=unique,archive=info['archiveSHA256'],
     ops=items,wire=mock.requests[offset:],replies=replies)
   with (dataset/f'{name}-{tid}.json').open('x',encoding='utf8')as f:f.write(pack(record))
   if n.startswith('edit-'):
    assert len(calls)>=2 and widgets>0,(name,statuses)
    expected_errors=1 if n in ('edit-error','edit-insert','edit-conflict')else 0
    assert statuses.count('failed')==expected_errors,(name,statuses,str(calls[-1].get('error'))[:145])
    if n!='edit-history':
     assert any((t.get('result')or{}).get('_meta',{}).get(KEY,{}).get('version')==2 for t in calls),name
   if n.startswith('pair-') or n=='exchange':
    result=json.loads(replies[-1][-1]['text'])
    assert all(s=='completed' for s in statuses)
    if n=='exchange':assert result==['sizes','total','adjusted','50']
    else:assert len(calls)==2 and result['overlap']>0
   app.rpc('thread/name/set',dict(threadId=tid,name=title))
   conversation=app.rpc('thread/read',dict(threadId=tid,includeTurns=False))['thread']
   path=Path(conversation['path']).resolve()
   assert path.is_relative_to(codex/'sessions') and path.is_file()
   catalog[name]=dict(name=name,thread=tid,title=title,rollout=str(path),completed=len(calls),states=statuses,
      widgets=widgets,fingerprint=unique,proof='audit/'+name+'-'+tid+'.json')
   assert (index.read_bytes()if index.exists()else b'')==original
   tmp=d/f'targets-{short_id()}.tmp'
   with tmp.open('xb')as f:f.write(json.dumps(catalog,ensure_ascii=False,indent=2).encode())
   os.replace(tmp,index)
   original=index.read_bytes()
   print(name,len(calls),'calls',statuses.count('failed'),'errors',widgets,'UI',flush=True)
   try:app.rpc('thread/unsubscribe',dict(threadId=tid))
   except ValueError:pass
if __name__=='__main__':seed(Path(sys.argv[1]),sys.argv[2],sys.argv[3:])
