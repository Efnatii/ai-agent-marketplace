"""Probe the stock App Server's public Native js schema. Never execute model output.
Caller provides an OpenRouter credential. Results intentionally store no prompt or arbitrary response."""
import json,time,hashlib,http.client,re,math
from pathlib import Path
from free_action_123 import cases
from route_choice_123 import pack,CLIENT,digest
def strings(x):
    if isinstance(x,str):yield x
    elif isinstance(x,dict):
        for value in x.values():yield from strings(value)
    elif isinstance(x,list):
        for value in x:yield from strings(value)
def select(schema,plugin,out,num,credential,hint=None):
    assert __debug__ and not out.exists() and num in range(len(cases))
    task,op,params=cases[num]
    tool=json.loads(schema.read_bytes())
    assert set(tool)=={'name','description','parameters'} and tool['name']=='mcp__native_js__js'
    props=tool['parameters']['properties']
    assert {'catalog','op','inputs','language','source_type','code','job_id','edit'}<=props.keys()
    src=(plugin/'skills/native-execution/SKILL.md').read_text('utf-8-sig').split('---',2)[2].strip()
    assert src.startswith('# Inline запуск кода') and len(src.encode())<=7000
    tables={k:v for k,v in params.items() if k in ('before','after','source')}
    if tables:task+='\n'+pack(tables)
    instruction='Одна задача. Выбери подходящий вызов и передай точные аргументы. Разрешены только чтение и анализ. Если нужны параметры, можно запросить справку.\n'
    if hint is not None:
        assert isinstance(hint,dict)and len(pack(hint))<655
        instruction+='Полученное описание полей из справки Native\n'+pack(hint)+'\n'
    messages=[{'role':'system','content':src},{'role':'user','content':instruction+task}]
    body={'model':'openrouter/free','service_tier':'default','stream':False,'store':False,'messages':messages,
          'tools':[{'type':'function','function':tool}],'tool_choice':'auto','max_tokens':4200,'reasoning':{'effort':'low','exclude':True}}
    # Check strings before JSON string escaping. No local path, account or service data.
    banned=r'(?i)[a-z]:[\\/]|https?://|/users/|/home/|bearer\s|password|\.codex|@|api_key|sk-[a-z0-9]{8}'
    assert all(not re.search(banned,s)for s in strings(body))
    raw=pack(body).encode()
    rec=dict(test=digest(Path(__file__).read_bytes()),case=num,model=CLIENT,wire=body['model'],tier=body['service_tier'],
        sent=digest(raw),surface=digest(pack(tool).encode()),skill=digest(src.encode()),public=True,synthetic=True,
        hint=bool(hint),toolExecution=False,started=time.time(),selected=False,exact=False)
    con=http.client.HTTPSConnection('openrouter.ai',timeout=85)
    try:
        con.request('POST','/api/v1/chat/completions',raw,{'Content-Type':'application/json','Authorization':'Bearer '+credential})
        response=con.getresponse()
        rec['http']=response.status
        data=response.read(2_000_000)
        rec['responseHash']=digest(data)
        if response.status!=200:raise ValueError('status')
        value=json.loads(data)
        usage=value.get('usage')or{}
        rec.update(reported=value.get('model'),usage={k:usage[k]for k in ['prompt_tokens','completion_tokens','total_tokens','cost']if k in usage})
        assert not usage.get('cost') and rec['reported']
        item,=value['choices']
        rec['finish']=item.get('finish_reason')
        call,=item['message'].get('tool_calls')or[]
        assert call['function']['name']==tool['name']
        arg=json.loads(call['function']['arguments'])
        assert type(arg)is dict
        rec['title']=bool(type(arg.get('title'))is str and 0<len(arg.get('title').strip())<=80)
        title=arg.pop('title',None)
        fmt=arg.pop('output_format',None)
        assert fmt in (None,'raw','report','raw_view')and (title is None or rec['title'])
        name='catalog'if'catalog'in arg else arg.get('op','code'if'code'in arg else 'other')
        if type(name)is str and re.fullmatch('[a-z._]{1,48}',name):rec['choice']=name
        rec['selected']=name==op
        wanted={'catalog':params}if op=='catalog'else {'op':op,'inputs':params}
        rec['fields']=sorted(k for k in arg if k in props)
        inner=arg.get('catalog'if op=='catalog'else 'inputs')
        if type(inner)is dict:
            rec['knownFields']=sorted(k for k in inner if k in params)
            rec['extraFields']=len(set(inner)-set(params))
            rec['mismatchedFields']=sorted(k for k in params if k not in inner or json.dumps(inner[k],sort_keys=True)!=json.dumps(params[k],sort_keys=True))
        if arg=={'op':'profile'}:arg['inputs']={}
        rec['exact']=json.dumps(arg,sort_keys=True)==json.dumps(wanted,sort_keys=True)
        if rec['exact']:rec['safe']=wanted
    except Exception as e:rec['failure']=type(e).__name__
    finally:
        con.close()
        rec['elapsed']=round(time.time()-rec['started'],3)
        with out.open('x',encoding='utf8')as f:json.dump(rec,f,ensure_ascii=False,indent=2)
        print({k:rec.get(k) for k in ('case','http','reported','selected','exact','title','choice','mismatchedFields','failure')},flush=True)
