"""Recover one recorded failure without replay. Compare host titles on exactly the same three failures."""
from desktop_cases129 import Audit,digest,group,route,load,make,pack,JS,local_host,check,result,MODEL
import sys
def verify(a):
    f=a.folder/'targets.json'
    ret=load(f)
    scenarios=[route('powershell','Проверить номер аппарата','throw "Нет позиции QF5"'),
               route('python','Сверить строку ведомости','raise ValueError("Не задана цена")'),
               route('bun','Проверить резерв по секции','throw Error("Проверьте количество")')]
    without=[{k:v for k,v in m.items()if k!='title'} for m in scenarios]
    recover=JS+'const req='+pack(scenarios[0])+';\n'+r"""
    const failed=await first(req);
    if(!failed.isError)throw Error('Missing refusal');
    const card=await N({show_error:true,title:'Показать причину отказа без повтора'});
    emit({ok:!!failed.isError&&!card.isError})"""
    spec=[('recovery','Причина отказа без повтора',recover,[scenarios[0]['title'],'Показать причину отказа без повтора'],1),
          ('unnamed','Старые вызовы без подписей',group(without),[None]*3,3),
          ('named','Те же вызовы с описаниями',group(scenarios),[m['title']for m in scenarios],3)]
    with local_host(a.cli,a.home,a.work,a.attempt/'host.log')as(c,fixture):
        for k,caption,src,titles,n in spec:
            if k in ret and ret[k]['ok']: continue
            t=c.rpc('thread/start',dict(model=MODEL,modelProvider='fixture',serviceTier='default',
                  allowProviderModelFallback=False,cwd=str(a.work),ephemeral=False))
            check(t['model']==MODEL and t['modelProvider']=='fixture'and t['sandbox']['type']=='readOnly','Profile')
            tid=t['thread']['id'];name='Native · '+caption
            native,=[e for e in c.catalog(tid)if e.get('name')=='native_js']
            check(native['tools']['js']['inputSchema']['required']==['title'],'Missing schema')
            answers,items=c.turn(tid,[src],name='Проверить карточку «'+caption+'»',timeout=120)
            ns=[e for e in items if e.get('type')=='mcpToolCall']
            errors=sum(v['status']=='failed'for v in ns)
            actual=[v['arguments'].get('title') for v in ns]
            check(not any(e['type']=='commandExecution' for e in items) and all(e['server']=='native_js' for e in ns),'Unexpected route')
            check(sorted(actual,key=str)==sorted(titles,key=str)and errors==n,str(actual))
            if k=='recovery':
                check(result(answers)['ok']and ns[1]['arguments'].get('show_error')and not ns[1]['arguments'].get('code'),'No repeat')
            c.rpc('thread/name/set',dict(threadId=tid,name=name))
            turns=c.rpc('thread/read',dict(threadId=tid,includeTurns=True))['thread']['turns']
            previous={q['id']:q['arguments'].get('title')for t in turns for q in t['items']if q['type']=='mcpToolCall'}
            check({q['id']:q['arguments'].get('title')for q in ns}==previous,'Different captions')
            ret[k]=dict(tid=tid,name=name,titles=actual,calls=len(ns),failed=errors,ok=True,inventory=a.log['inventory'],script=digest(__file__))
            print(k,len(ns),errors,flush=True)
            tmp=a.folder/'targets-extra.json';make(tmp,ret);tmp.replace(f)
        check(not fixture.failures and len(ret)==12,'Check all saved cases')
    a.validate()
if __name__=='__main__':verify(Audit(*sys.argv[1:]))
