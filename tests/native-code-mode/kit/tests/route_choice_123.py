"""Live route selection only. Does not execute replies or send paths, logs, tools or private instructions."""
import json, sys, os, re, time, hashlib, http.client, subprocess, tomllib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
WIRE='openrouter/openrouter/free'
CLIENT='openrouter/openrouter-free'
# Accepted choices, then what an agent actually sees. Never put the first element into the prompt.
TASKS=[
 ('table.diff','Сравни две таблицы в памяти по артикулу и найди изменившиеся позиции.'),
 ('document.read','Извлеки текст с 3-й и 8-й страниц локального PDF.'),
 ('powershell','Выполни командлет Get-Service для списка системных служб.'),
 ('recipe.search','Найди ранее проверенный рецепт сверки сметы, ничего не запускай.'),
 ('table.check','Проверь строки на пропуски, повторные ключи, единицы измерения и полноту страниц.'),
 ('job_id','Дождись результата уже начатой фоновой задачи, идентификатор известен.'),
 ('index.search','Найди фразу в уже построенном локальном индексе проекта.'),
 ('apply_patch','Исправь конкретную опечатку в файле проекта, не запуская скрипт.'),
 ('catalog','Подбери установленную библиотеку распознавания сканов.'),
 ('profile','Покажи время и объём вызовов этого подключения.'),
 ('python','Вычисли медиану через библиотеку Python numpy.'),
 ('document.diff','Найди, что именно изменилось между двумя редакциями документа.'),
 ('job_ids','У меня четыре идентификатора задач, дождись первой завершившейся одним вызовом.'),
 ('index.source','Покажи исходную страницу по названному номеру записи в готовом индексе.'),
 ('object.trace','Узнай происхождение версии сохранённого набора данных.'),
 ('service_mcp','Запроси деталь у подключённого сервиса КОМПАС-3D по обозначению.'),
 ('calc.update','С учётом поправки к двум строкам пересчитай затронутые позиции сохранённой сметы.'),
 ('bun','Выполни фрагмент TypeScript без записи в файл.'),
 ('edit','В уже сохранённой ячейке исправь только строки 5–6 и выполни новый вариант.'),
 ('save_as','Сохрани результат расчёта Python по имени для следующей ячейки PowerShell.'),
 ('document.verify','Проверь качество извлечения текста из локального документа.'),
 ('query sql','Выполни только чтение SQL с группировкой по артикулу.'),
 ('table.page','Получить ещё двадцать строк сохранённой таблицы по ссылке, начиная с 800.'),
 ('checkpoint.get','Загрузи контрольную точку ранее начатой операции по идентификатору.'),
 ('doctor','Уточни, какие дополнительные среды выполнения доступны в текущей установке.'),
 ('script_path','Запусти существующий скрипт .ps1 двумя аргументами без переписывания текста.'),
 ('recipe.plan','Покажи проверенные шаги готового рецепта и необходимые привязки без выполнения.'),
 ('index.impact','Найди затронутые документы проекта по изменившимся тегам в готовом индексе.'),
 ('object.page','Возьми только байты 400–500 сохранённой версии объекта.'),
 ('code_mode','Одновременно запроси данные из двух разных сервисов и по их ответам вычисли точный третий запрос.')]
def digest(b):return hashlib.sha256(b).hexdigest()
def pack(o):return json.dumps(o,ensure_ascii=False,separators=(',',':'))
def surface(plugin,node):
    proc=subprocess.run([node,str(ROOT/'tests/discovery_surface.mjs'),str(plugin)],capture_output=True,check=True,timeout=22,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    d=json.loads(proc.stdout)
    skill=(plugin/'skills/native-execution/SKILL.md').read_text('utf-8-sig')
    front=skill.split('description: >-',1)[1].split('\n---',1)[0]
    return 'Native (native_js.js): '+d['description']+'\nop: '+d['op']+'\n'+', '.join(d['parameters'])+'\nlanguage: '+', '.join(d['languages'])+'\n'+front.strip()
def make_prompt(s,tasks):
    return ('Выбери лучший первый способ для каждой независимой задачи. Если есть готовое действие, используй его. '
      'Без запусков и объяснений. Верни только JSON массив ровно из '+str(len(tasks))+' строк в исходном порядке. '
      'Строка = точное имя значения op (например help), имя определяющего поля вызова (например job_id), '
      'или имя языка для кода (например python). Другие возможности среды: apply_patch для правок файлов, '
      'service_mcp для конкретного сервиса, code_mode для координации нескольких инструментов и shell для терминала.\n'
      +s+'\nЗадачи:\n'+'\n'.join(str(i+1)+'. '+q for i,(_,q) in enumerate(tasks)))
def parse(text,n):
    txt=text.strip()
    if txt.startswith(chr(96)*3):txt=re.sub(r'^.{3}(?:json)?\s*','',txt.removesuffix(chr(96)*3))
    v=json.loads(txt)
    assert type(v)==list and len(v)==n and all(isinstance(a,str)and re.fullmatch('[a-zA-Z0-9_.-]{1,64}',a)for a in v)
    return v
def run(plugin,node,out,group,profile):
    assert __debug__ and group in (0,1,2) and not out.exists()
    cfg=tomllib.loads((profile/'config.toml').read_text('utf-8-sig'))
    assert cfg['model']==CLIENT and cfg['service_tier']=='default' and cfg['model_providers'][cfg['model_provider']]['base_url'].rstrip('/')=='http://127.0.0.1:18359/v1'
    surf=surface(plugin,node)
    tasks=TASKS[group*10:group*10+10]
    prompt=make_prompt(surf,tasks)
    assert len(prompt)<5600 and not re.search(r'(?i)[a-z]:\\|https?://|/users/|Bearer|password|\.codex|@|api_key|sk-[a-z0-9]{8}',prompt)
    raw=pack(dict(model=WIRE,service_tier='default',store=False,stream=True,reasoning={'effort':'medium'},input=[dict(role='user',content=[dict(type='input_text',text=prompt)])])).encode()
    record=dict(harness=digest(Path(__file__).read_bytes()),group=group,model=CLIENT,wire=WIRE,tier='default',sent=digest(raw),surface=digest(surf.encode()),characters=len(surf),synthetic=True,toolExecution=False,started=time.time(),ok=False)
    conn=http.client.HTTPConnection('127.0.0.1',18359,timeout=90)
    try:
        conn.request('POST','/v1/responses',raw,{'Content-Type':'application/json','Accept':'text/event-stream'})
        r=conn.getresponse()
        record['http']=r.status
        data=r.read(3_000_000)
        record['responseHash']=digest(data)
        if r.status!=200:raise ValueError('HTTP '+str(r.status))
        events=[json.loads(line[5:])for line in data.splitlines()if line.startswith(b'data:')and line[5:].strip().startswith(b'{')]
        response,=[ev['response']for ev in events if ev.get('type')=='response.completed']
        record.update(reported=response.get('model'),usage=response.get('usage'),reportedTier=response.get('service_tier'))
        assert all(e['type']in ('message','reasoning')for e in response['output'])
        txt=''.join(v.get('text','') for item in response['output']if item['type']=='message'for v in item['content']if v['type']=='output_text')
        record['answer']=digest(txt.encode())
        choices=parse(txt,len(tasks))
        record['cases']=[dict(index=group*10+i+1,choice=v,accepted=v in a.split()) for i,((a,_),v)in enumerate(zip(tasks,choices,strict=True))]
        record.update(ok=True,correct=sum(x['accepted'] for x in record['cases']))
    except Exception as e:
        record['failure']=type(e).__name__
        raise
    finally:
        conn.close()
        record['elapsed']=round(time.time()-record['started'],3)
        with out.open('x',encoding='utf8')as f:json.dump(record,f,ensure_ascii=False,indent=2)
        print({k:record.get(k) for k in ('group','http','reported','ok','correct','failure','elapsed')})
def direct(plugin,node,out,group,credential,model='openrouter/free',*,structured=False):
    """Direct official API when the optional test gateway is offline. No redirects, no tools, no fallback."""
    assert __debug__ and group in range(3) and model=='openrouter/free' and not out.exists()
    assert credential and isinstance(credential,str)
    surf=surface(plugin,node)
    tasks=TASKS[10*group:10*group+10]
    prompt=make_prompt(surf,tasks)
    assert len(prompt)<5600 and not re.search(r'(?i)[a-z]:\\|https?://|/users/|Bearer|password|\.codex|@|api_key|sk-[a-z0-9]{8}',prompt)
    body=dict(model=model,service_tier='default',stream=False,store=False,messages=[dict(role='user',content=prompt)])
    if structured:
        # Avoid unbounded replies. This schema constrains the shape only, never the available actions.
        body.update(max_tokens=2560,reasoning={'effort':'low','exclude':True},response_format={'type':'json_schema','json_schema':{
            'name':'routes','strict':True,'schema':{'type':'object','additionalProperties':False,'required':['routes'],
            'properties':{'routes':{'type':'array','items':{'type':'string'},'minItems':len(tasks),'maxItems':len(tasks)}}}}})
        body['messages'][0]['content']=prompt.replace('JSON массив','объект JSON с полем routes, массив')
    raw=pack(body).encode()
    record=dict(harness=digest(Path(__file__).read_bytes()),group=group,model=CLIENT,wire=model,tier='default',sent=digest(raw),surface=digest(surf.encode()),characters=len(surf),synthetic=True,toolExecution=False,started=time.time(),ok=False)
    record['structured']=structured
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
        txt=choice['message']['content'] or ''
        record['answer']=digest(txt.encode())
        if structured:
            obj=json.loads(txt)
            if type(obj)==dict:txt=pack(obj['routes'])
        choices=parse(txt,len(tasks))
        record['cases']=[dict(index=10*group+i+1,choice=v,accepted=v in a.split()) for i,((a,_),v)in enumerate(zip(tasks,choices,strict=True))]
        record.update(ok=True,correct=sum(x['accepted'] for x in record['cases']))
    except Exception as e:
        record['failure']=type(e).__name__
    finally:
        conn.close()
        record['elapsed']=round(time.time()-record['started'],3)
        with out.open('x',encoding='utf8')as f:json.dump(record,f,ensure_ascii=False,indent=2)
        print({k:record.get(k) for k in ('group','http','reported','ok','correct','failure','elapsed')})
if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]),int(sys.argv[4]),Path(sys.argv[5]))
