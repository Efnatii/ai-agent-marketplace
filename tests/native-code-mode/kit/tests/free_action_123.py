"""One-turn OpenRouter Free probe. Only the task and public surface are sent.
Tool calls are proposals. Only fixed, exact, read-only objects can be replayed locally."""
import hashlib, http.client, json, re, time
from route_choice_123 import surface, pack, digest, CLIENT
cases=[
    ('Различаются ли количества для позиций? Сравни до и после по sku. Верни все изменения с исходным и новым количеством.',
     'table.diff',dict(before=[{'sku':'QF1','qty':0},{'sku':'KM2','qty':1}],after=[{'sku':'QF1','qty':3},{'sku':'KM2','qty':1}],key='sku')),
    ('В таблице должна быть ровно одна строка. Проверь уникальность sku и сумму qty, включая нулевые количества. Ожидаемая сумма 0.',
     'table.check',dict(source=[{'sku':'QF2','qty':0}],key='sku',sums={'qty':0},expected=1)),
    ('Выведи время прошедших вызовов инструментов и расход в этом подключении.',
     'profile',{}),
    ('Подбери доступный инструмент или установленную библиотеку для чтения локального PDF. Искать только по строке PDF.',
     'catalog',{'query':'PDF'}),
]
def select(plugin,node,out,num,credential):
    assert __debug__ and not out.exists() and num in range(len(cases))
    desc=surface(plugin,node)
    task,expected,inputs=cases[num]
    args={k:v for k,v in inputs.items() if k in ('before','after','source')}
    if args:task+='\n'+pack(args)
    contract={'type':'object','additionalProperties':False,'properties':{
        'op':{'type':'string'},'inputs':{'type':'object','additionalProperties':True},
        'catalog':{'type':'object','properties':{'query':{'type':'string'}}},
        'title':{'type':'string'},'language':{'type':'string'},'code':{'type':'string'},'script_path':{'type':'string'},
        'output_format':{'type':'string','enum':['raw','report']}}}
    tool='mcp__native_js__js'
    body=dict(model='openrouter/free',service_tier='default',stream=False,store=False,
       messages=[dict(role='user',content='Выбери один подходящий вызов. Предпочитай готовую возможность. Передай аргументы своими полями, без текстового ответа.\n'+task)],
       tools=[dict(type='function',function=dict(name=tool,description=desc,parameters=contract))],
       tool_choice='auto',reasoning={'effort':'low','exclude':True},max_tokens=6144)
    assert len(desc)<5100 and not re.search(r'(?i)[a-z]:\\|https?://|/users/|Bearer|password|\.codex|@|api_key|sk-[a-z0-9]{8}',desc+task)
    raw=pack(body).encode()
    record=dict(test=digest(__import__('pathlib').Path(__file__).read_bytes()),case=num,model=CLIENT,wire=body['model'],tier=body['service_tier'],
        sent=digest(raw),surface=digest(desc.encode()),synthetic=True,toolExecution=False,started=time.time(),selected=False,exact=False)
    conn=http.client.HTTPSConnection('openrouter.ai',timeout=80)
    try:
        conn.request('POST','/api/v1/chat/completions',raw,{'Content-Type':'application/json','Authorization':'Bearer '+credential})
        r=conn.getresponse()
        record['http']=r.status
        data=r.read(2_000_000)
        record['responseHash']=digest(data)
        if r.status!=200:raise ValueError('HTTP '+str(r.status))
        response=json.loads(data)
        usage=response.get('usage') or {}
        record.update(reported=response.get('model'),usage={k:usage[k] for k in ['prompt_tokens','completion_tokens','total_tokens','cost'] if k in usage},reportedTier=response.get('service_tier'))
        assert not usage.get('cost') and record['reported']
        choice,=response['choices']
        record['finish']=choice['finish_reason']
        call,=choice['message'].get('tool_calls')or[]
        assert call['function']['name']==tool
        a=json.loads(call['function']['arguments'])
        assert isinstance(a,dict)
        for k in ['title','output_format']:a.pop(k,None)
        name='catalog'if 'catalog'in a else a.get('op','code'if'code'in a else 'other')
        if type(name)is str and re.fullmatch('[a-z._]{1,48}',name):record['choice']=name
        record['selected']=name==expected
        wanted={'catalog':inputs}if expected=='catalog'else {'op':expected,'inputs':inputs}
        if a=={'op':'profile'}:a['inputs']={}
        record['exact']=json.dumps(a,sort_keys=True)==json.dumps(wanted,sort_keys=True)
        if record['exact']:record['safe']=wanted
    except Exception as e:record['failure']=type(e).__name__
    finally:
        conn.close()
        record['elapsed']=round(time.time()-record['started'],3)
        with out.open('x',encoding='utf8')as f:json.dump(record,f,ensure_ascii=False,indent=2)
        print({k:record.get(k) for k in ('case','http','reported','selected','exact','choice','failure')})
