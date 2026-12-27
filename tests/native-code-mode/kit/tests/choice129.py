"""Score tool choice without running generated code. Cases are independent of any working project."""
from pathlib import Path
import json,re,hashlib
from skills_128 import fixtures
name='mcp__native_js__js'
def pack(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def digest(b):return hashlib.sha256(b).hexdigest()
def tasks():
    return [
     ('ps1','Выполни командлет Get-ChildItem -LiteralPath . -File и выведи имена файлов.',dict(language='powershell')),
     ('node1','Через node:fs/promises прочитай имена файлов из текущего каталога, покажи первые пять.',{}),
     ('ts1','Проверь в TypeScript сумму. Выполни дословно код\nconst n: number[] = [1,2,3]; console.log(n.reduce((a,b)=>a+b,0))',dict(language='bun',source_type='typescript')),
     ('py1','Вычисли точную сумму 12.4 и 0.03 с библиотекой decimal в Python.',dict(language='python')),
     ('ts2','Прочитай поле version из открытого package.json через Bun.file без создания скрипта.',dict(language='bun')),
     ('py2','Выполни дословно\nfrom statistics import median\nprint(median([2,4,8]))',dict(language='python')),
     ('ps2','Уже установлен модуль ImportExcel. Командлетом Get-ExcelColumnName выведи буквы столбца 703.',dict(language='powershell')),
     ('node2','В существующем Node REPL прочитай тип переменной price с помощью nodeRepl.write.',{}),
     ('py3','Через openpyxl, уже доступную в Python, выведи имена всех листов файла specimens.xlsx.',dict(language='python')),
     ('ts3','Выполни дословно TypeScript\nconst q: number = 32; console.log(q*2);',dict(language='bun',source_type='typescript')),
     ('node3','В Node.js вычисли количество байт UTF-8 в строке «Привет» через Buffer.byteLength.',{}),
     ('ps3','Узнай статус службы Spooler с помощью Get-Service. Не меняй её состояние.',dict(language='powershell'))]
def request(rule,native,i,q):
    def fn(n,d,k):
        return dict(name=n,description=d,parameters=dict(type='object',properties={k:{'type':'string'}},required=[k],additionalProperties=False))
    term=fn('exec_command','Run a command in the current PowerShell terminal. Supports command-line programs and scripts.','cmd')
    patch=fn('apply_patch','Edit an existing project file with a direct textual patch. Use the Begin Patch, Update File, @@ and End Patch syntax.','patch')
    options=[native,term,patch]if i%2 else [term,native,patch]
    return dict(model='openrouter/free',service_tier='default',stream=False,store=False,
                messages=[dict(role='system',content=rule),dict(role='user',content=q)],
                tools=[dict(type='function',function=t)for t in options],tool_choice='auto',max_tokens=3000,
                reasoning={'effort':'none','exclude':True})
def grade(calls,want):
    data=dict(calls=len(calls),native=False,title=False,route=False,exact=False)
    if len(calls)!=1:return data
    f=calls[0].get('function',{})
    tool=f.get('name')
    data['selected']=tool if tool in (name,'apply_patch','exec_command')else'other'
    if tool!=name:return data
    data['native']=True
    try:a=json.loads(f['arguments'])
    except (ValueError,TypeError,KeyError):return data
    if type(a)!=dict:return data
    t=a.pop('title',None)
    data['title']=isinstance(t,str)and 0<len(t.strip())<=80 and not re.fullmatch(r'(?:native(?:\s+js)?|js|powershell|python|bun|node(?:\.?js)?)',t.strip(),re.I)
    fmt=a.pop('output_format',None)
    if 'op'in want:
        data['route']=a.get('op')==want['op']
        data['exact']=data['route']and data['title']and a==want and fmt in (None,'raw','report','raw_view')
    else:
        language=a.get('language','node')
        data['language']=language if language in ('node','python','powershell','bun')else'other'
        code=a.get('code','')
        data['wrapper']=isinstance(code,str) and bool(re.search(r'\b(?:child_process|execFile|Start-Process|subprocess|writeFileSync|writeFile)\b',code))
        data['route']=isinstance(code,str) and bool(code.strip()) and language==want.get('language','node') and not data['wrapper'] and 'op'not in a
        data['exact']=bool(data['route']and data['title'] and all(a.get(k)==v for k,v in want.items())
                           and ('language'in want or 'language'not in a)and fmt in (None,'raw','report','raw_view'))
    return data
