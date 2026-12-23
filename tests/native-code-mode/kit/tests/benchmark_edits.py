"""Paired line-edit report benchmark. No online model. Request, response and MCP bytes are measured separately."""
from pathlib import Path
import argparse, time, re, statistics, math, random, hashlib, json, sys, os
sys.dont_write_bytecode=True
from session_client import Client,BASE,pack,digest,content
from line_edits import cases
KEY='native-execution/revision'
def bootstrap(rows):
 def gain(rows):
  before=statistics.median(x['full']['ms'] for x in rows)
  return 100*(1-statistics.median(x['edit']['ms'] for x in rows)/before)
 g=random.Random(111)
 ci=sorted(gain(g.choices(rows,k=len(rows)))for i in range(10000))
 delay={a:round(sorted(x[a]['ms']for x in rows)[math.ceil(len(rows)*.90)-1],3)for a in ('full','edit')}
 med=lambda key:{a:statistics.median(x[a][key] for x in rows) for a in ('full','edit')}
 return dict(median=med('ms'),p90=delay,gain=round(gain(rows),3),interval=[round(n,3)for n in (ci[249],ci[9749])],
     speedup=len(rows)==20 and gain(rows)>=15 and ci[249]>0 and delay['edit']<=1.1*delay['full'],
     comparable={heat:sum(x['heat']==heat for x in rows) for heat in ('warm','cold')},
     **{name:med(name)for name in ('request','content','transport','allTokens','inputTokens','resultTokens')})
def metrics(enc,spec,result,ms):
 request=pack(spec)
 answer=pack(result['content'])
 counts=([len(enc.encode(v,disallowed_special=()))for v in (request,answer)]if enc else [0,0])
 return dict(ms=round(ms,3),request=len(request.encode()),content=len(answer.encode()),
   transport=len(pack(result).encode()),inputTokens=counts[0],resultTokens=counts[1],allTokens=sum(counts))
def make(row,form):
 tag,lang,typ,code,patch,want=row
 sep='#' if lang in ('python','powershell') else '//'
 # The same executable source is supplied in both arms, including whitespace.
 pad=''.join(f'{sep} Практикум. Расчёт количества. Позиция {i:03d}\n' for i in range(120)) if form=='long' else ''
 new=code.split('\n')
 for part in sorted(patch,key=lambda p:-p['start']):
  new[part['start']-1:part.get('end',part['start'])]=part['text'].split('\n')
 steps=[{**item,'start':item['start']+pad.count('\n'),**({'end':item['end']+pad.count('\n')}if 'end'in item else {})}for item in patch]
 extra=({'language':lang,'yield_after_ms':15000}if lang else {})|({'source_type':typ}if typ else {})
 return extra,pad+code,pad+'\n'.join(new),steps,want
def measure(args,enc,case,form,index):
 extra,original,new,patch,want=make(case,form)
 cold=index%4 in (0,3)
 row=dict(index=index,heat='cold'if cold else'warm',order=['full','edit'][::1 if index%2==0 else -1],
          language=case[0],sample=form,accepted=False,codeHash=hashlib.sha256(new.encode()).hexdigest())
 with Client(args.home,args.project,args.plugin/'agent.mjs')as c:
  row['engine']=c.server['version']
  for arm in row['order']:
   suffix='A'if arm=='full'else'B'
   session='study'+suffix
   start='initial'+suffix
   before=dict(title='Рассчитать исходную стоимость',code=original,code_ref=start,
     session_id='seed'+suffix if cold else session,output_format='raw',**extra)
   initial=c.until(c.call(**before))
   assert not initial.get('isError')and initial['_meta'][KEY]['ref']==start,content(initial)[:160]
   choice=dict(title='Проверить стоимость заказа',session_id=session,code_ref='final'+suffix)
   if arm=='full':
    choice.update(code=new,**extra)
   else:
    choice.update(edit=dict(ref=start,changes=patch))
    if 'language'in extra:choice['yield_after_ms']=15000
   tick=time.perf_counter_ns()
   response=c.call(**choice)
   ms=(time.perf_counter_ns()-tick)/1e6
   row[arm]=metrics(enc,choice,response,ms)
   assert not response.get('isError') and response['_meta'][KEY]['ref']=='final'+suffix
   text=content(response)
   # Check a separate line of the real Report. An expected number inside the source does not count.
   assert re.search(r'(?m)^'+re.escape(want)+r'\s*$',text),repr(text[-390:])
   check=c.call(edit=dict(action='show',ref='final'+suffix),output_format='raw',title='Сверить фактическую версию')
   assert not check.get('isError') and check['structuredContent']['code']==new
  row['accepted']=True
 return row
def main():
 p=argparse.ArgumentParser()
 for n in ['home','project','out']:p.add_argument(n,type=Path)
 p.add_argument('--plugin',type=Path,default=BASE/'plugins/native-code-mode')
 p.add_argument('--pilot',action='store_true')
 p.add_argument('--languages',nargs='+',default=['python','node','bun','powershell','typescript'])
 p.add_argument('--size',choices=['short','long','both'],default='both')
 p.add_argument('--tokens',action='store_true')
 a=p.parse_args()
 assert __debug__ and not (a.home/'auth.json').exists()
 enc=None
 if a.tokens:
  import tiktoken
  enc=tiktoken.get_encoding('o200k_base')
 inputs=dict(benchmark=digest(Path(__file__)),cases=digest(BASE/'tests/line_edits.py'),agent=digest(a.plugin/'agent.mjs'),
   inventory=digest(BASE/'inventory.json'),model=False,route='stdio',format='report',tokenizer=enc.name if enc else None,
   tokenizerVersion=tiktoken.__version__ if enc else None,language=a.languages,size=a.size,pilot=a.pilot)
 report=json.loads(a.out.read_bytes())if a.out.exists()else dict(inputs=inputs,pairs=[],errors=[],summary={})
 assert report['inputs']==inputs
 def save():
  tmp=a.out.with_suffix('.stage')
  tmp.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
  os.replace(tmp,a.out)
 total=1 if a.pilot else 20
 for title in a.languages:
  item=next(it for it in cases if it[0]==title)
  for form in (['short','long']if a.size=='both'else[a.size]):
   group=title+'-'+form
   for i in range(total):
    if any(x['group']==group and x['index']==i for x in report['pairs']+report['errors']): continue
    t=time.perf_counter()
    try:
     row=measure(a,enc,item,form,i)
     report['pairs'].append(dict(group=group,**row))
    except Exception as e:
     report['errors'].append(dict(group=group,index=i,why=type(e).__name__,ms=round((time.perf_counter()-t)*1000,1)))
     save()
     raise
    save()
   rows=[x for x in report['pairs']if x['group']==group]
   if len(rows)==total:
    m=report['summary'][group]=bootstrap(rows)
    save()
    print(group,len(rows),'median',m['median'],'tokens',m['allTokens'],'p90',m['p90'],flush=True)
 assert not report['errors'] and all(x['accepted'] for x in report['pairs'])
if __name__=='__main__':main()
