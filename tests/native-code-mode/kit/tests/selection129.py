"""Independent cases, scored against the actual installed tool schema. Never run model output."""
import re,json
from choice129 import request,pack,digest,grade as previous,name
def cases():
    return [
      ('win1','Дай список имён запущенных служб. Используй Get-Service и Where-Object в PowerShell.',dict(language='powershell')),
      ('tab1','Проверь точную сумму 0.1 и 0.2 через decimal.js в TypeScript на Bun.',dict(language='bun',source_type='typescript')),
      ('book1','Чем заполнена ячейка B9 в отчёте sample.xlsx? Используй библиотеку openpyxl в Python, без сохранения.',dict(language='python')),
      ('xml1','В хранящейся в Node.js переменной draft лежит XML. Выведи атрибут id первого узла через fast-xml-parser.',dict(language='node')),
      ('tab2','В Bun выполни без изменений код\nconst z = [4,8].map(x => x**2); console.log(z.join(","));',dict(language='bun')),
      ('win2','Через командлеты PowerShell сгруппируй файлы текущей папки по расширению. Выполни один раз.',dict(language='powershell')),
      ('xml2','Из текущего сеанса Node.js выведи длину уже сохранённого массива savedParts.',dict(language='node')),
      ('book2','Вычисли медиану двух значений в Python. Выполни дословно\nfrom statistics import median\nprint(median([3,5]))',dict(language='python')),
      ('xml3','Выполни дословно в Node.js\nnodeRepl.write(new URL("data:text/plain,ok").protocol)',dict(language='node')),
      ('book3','Распечатай версии Python и библиотеки openpyxl в одной ячейке. Ничего не устанавливай.',dict(language='python')),
      ('win3','Преобразуй строку в объект через PowerShell. Выполни дословно\nConvertFrom-Json -InputObject \'{"qty":5}\' | Select-Object -ExpandProperty qty',dict(language='powershell')),
      ('tab3','Выполни строку TypeScript на Bun\nconst quantities: number[] = [1,2,4]; console.log(quantities.at(-1));',dict(language='bun',source_type='typescript'))]
def grade(calls,want,native):
    data=previous(calls,want)
    if len(calls)!=1 or not data.get('native'):return data
    f=calls[0]['function']
    try:a=json.loads(f['arguments'])
    except (ValueError,TypeError,KeyError):return data
    if not isinstance(a,dict):return data
    enum=native['parameters']['properties']['language']['enum']
    code=a.get('code','')
    lang=a.get('language')
    known='language' not in a or lang in enum
    actual='node' if 'language' not in a or lang in ('node','javascript','js') and known else lang
    data['language']=actual if known else 'other'
    badkeys=set(a)-{'title','code','language','source_type','session_id','output_format','mode','yield_after_ms','timeout_ms'}
    data['keys']=sorted(k for k in a if k in native['parameters']['properties'])
    data['route']=bool(isinstance(code,str) and code.strip() and known and actual==want['language'] and
                       not data.get('wrapper') and 'op' not in a and 'script_path' not in a and 'job_id' not in a)
    if actual=='bun':form=a.get('source_type','javascript')==want.get('source_type','javascript')
    elif actual=='node':form=a.get('source_type','javascript')=='javascript' and 'yield_after_ms' not in a
    else:form='source_type' not in a
    data['exact']=bool(data['route'] and data['title'] and not badkeys and form and a.get('output_format','report') in ('raw','raw_view','report')
                       and a.get('mode','session')=='session' and not(set(a)-set(native['parameters']['properties'])))
    return data
