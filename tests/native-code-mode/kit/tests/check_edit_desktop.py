"""Validate every activated Native and Code Mode tab, not just the last one."""
from pathlib import Path
import hashlib,json,re,sys
def read(f):return json.loads(f.read_bytes())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
languages=dict(node='javascript',bun='javascript',typescript='typescript',
               powershell='powershell',powershell_crlf='powershell')
expected={'python','node','bun','typescript','powershell','powershell_crlf','multiline',
          'empty-row','insert','long-source','show','error','branch','history','conflict'}
def verify(scene):
 key=scene['name'].split('-edit-')[-1]
 assert key in expected and scene['matched'] and scene['loaded'] is not None
 first=scene['initial']
 tabs=scene['tabs']
 assert len(tabs)=={'branch':9,'show':6,'history':6,'conflict':5}.get(key,4)
 assert len({u['j'] for u in tabs})==len(tabs)
 for u in [first,*tabs]:
  assert u['fields'] and u['visibility']=='visible',(key,u.get('j'))
  assert 'Результат этого вызова недоступен' not in u['text'] and 'Повторить чтение' not in u['text']
  assert 'Полный результат недоступен' not in u['text'] and 'Сравнение версий недоступно' not in u['text']
  assert all(x['ownControls']<=1 for x in u['fields'])
  assert u['tabStrip']['scrollBar']=='none'
 if key=='history':
  assert 'двойная · v2' in first['text'] and 'база · v1' in first['text']
 else:
  assert first['fields'][0]['name']=='Код · '+languages.get(key,'python')
  if key=='show':
   assert 'print(amount * 2)' in first['text'] and 'amount = 21' not in first['text']
   assert len(first['fields'])==1
  else:
   out=[p['start'].partition('\n')[2].strip() for p in first['fields']if p['name'].startswith('Вывод · ')]
   if key=='conflict':
    assert out in (['42'],['63'])
   else:
    assert out==[dict(python='540.00',multiline='for value in [1, 2]: pass',error='42.0',branch='7').get(key,'42')],(key,out)
   if key!='branch':
    assert 'Только код' in first['text'] and '\nv2\n' in first['text']
    for mark in (['−'] if key=='empty-row' else ['+'] if key=='insert' else ['+','−']):
     assert re.search(r'\n'+re.escape(mark)+r'[1-9]\d*\n',first['text'])
 if key in ('branch','history','show'):
  assert 'Только код' in tabs[3]['text'] and 'print(amount * 2)' in tabs[3]['text']
  assert '\nv2\n' in tabs[3]['text'] and '42' in tabs[3]['fields'][1]['start']
 if key=='branch':
  assert '\nv3\n' in tabs[5]['text'] and '\nv1\n' in tabs[6]['text']
  assert 'amount = 7' in tabs[6]['text']
 if key=='conflict':
  assert any('Версия уже изменилась' in t['text'] and 'Код не выполнялся' in t['text'] and
             t['fields'][0]['name'].startswith('Ошибка')for t in tabs)
 if key in ('insert','error'):
  assert any('Ошибка · stderr' in t['text'] and ('ZeroDivisionError' if key=='error'else'NameError')in t['text']for t in tabs)
 return key
def main(d,inventory,out,groups):
 result={}
 for n in groups:
  g=read(d/f'guard-{n}.json')
  launch=read(d/f'desktop-launch-{n}.json')
  frame=d/f'frames-{n}'
  r=read(frame/'renderer.json')
  assert g['inventory']==sha(inventory) and g['accepted'] and g['signed'] and g['returned']
  assert g['currentDesktopPreserved'] and g['desktopsMatch'] and not g['testFocused']
  assert r['desktop']==g['target']==launch['window']['WindowDesktop']!=g['active']
  assert r['pid']==launch['pid']==g['app'] and launch['exited'] and launch['passed']
  assert not r['exceptions'] and not r.get('error')
  assert all(x['intact']for x in g['historyCheck'].values())
  for scene in r['scenes']:
   k=verify(scene)
   assert k not in result
   result[k]=dict(opened=len(scene['tabs']),screen=sha(frame/(scene['prefix']+'-window.png')),
                  tabs=[sha(frame/(t['file']+'.png')) for t in scene['tabs']],
                  proof=sha(frame/'renderer.json'),guard=sha(d/f'guard-{n}.json'))
 assert set(result)==expected
 with out.open('x',encoding='utf8')as f:json.dump(dict(inventory=sha(inventory),cases=result),f,indent=2)
 print('Проверено окон',len(groups),'вариантов',len(result),'вкладок',sum(x['opened']for x in result.values()))
if __name__=='__main__':
 assert __debug__
 main(*map(Path,sys.argv[1:4]),sys.argv[4:])
