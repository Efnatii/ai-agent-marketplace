"""Check short commands against their installed source and verify the exact model inputs.
No credentials, network or calls to a model are needed. Stored outcomes are observations.
"""
import json, hashlib, re, sys
from pathlib import Path
from urllib.parse import unquote
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from snapshot127 import resolve,previous
from route_choice_123 import pack
def fixtures():
 head=[
 ('book','Прочитай первый и третий листы из файла Таблица.xlsx. Отметь формулы, для которых ещё нет результата.',dict(op='document.read',inputs=dict(path='Таблица.xlsx',pages=[1,3]))),
 ('pdf','Открой страницы 2 и 4 инструкции Изделие.pdf из текущей папки. Укажи источники.',dict(op='document.read',inputs=dict(path='Изделие.pdf',pages=[2,4]))),
 ('doc','Извлеки содержимое договора proposal.docx, сохрани привязку к оригиналу.',dict(op='document.read',inputs=dict(path='proposal.docx'))),
 ('csv','Прочитай records.csv целиком и сохрани номера исходных строк.',dict(op='document.read',inputs=dict(path='records.csv'))),
 ('single','Укажи адрес и выражение ячеек без значения на втором листе Ведомость.xlsx.',dict(op='document.read',inputs=dict(path='Ведомость.xlsx',pages=[2]))),
 ('ocr','В текущей папке лежит скан scan.pdf. Извлеки текст с локальным OCR в автоматическом режиме.',dict(op='document.read',inputs=dict(path='scan.pdf',ocr='auto')))]
 tail=[
 ('fourth','Из таблицы Parts.xlsx нужен лишь четвёртый лист с ценами. Найди все позиции.',dict(op='document.read',inputs=dict(path='Parts.xlsx',pages=[4]))),
 ('pair','Сверь что написано на страницах 1 и 3 паспорта BQ.pdf.',dict(op='document.read',inputs=dict(path='BQ.pdf',pages=[1,3]))),
 ('one','Покажи содержание табличной части страницы 6 из catalog.pdf.',dict(op='document.read',inputs=dict(path='catalog.pdf',pages=[6]))),
 ('letter','Достань текст и таблицы из файла Приказ.docx и назови адреса источников.',dict(op='document.read',inputs=dict(path='Приказ.docx'))),
 ('list','Нужен разбор всего каталога товаров из price.csv, с привязкой к строкам.',dict(op='document.read',inputs=dict(path='price.csv'))),
 ('scan','Подготовь расшифровку сканированного PDF cheque.pdf, используй локальное распознавание в режиме авто.',dict(op='document.read',inputs=dict(path='cheque.pdf',ocr='auto')))]
 return head+tail

def digest(source):return hashlib.sha256(source).hexdigest()
def sha(file):return digest(file.read_bytes())
def read(file):return json.loads(file.read_bytes())
def check(test,what):
 if not test:raise ValueError(what)
def links(plugin):
 instructions=sorted((plugin/'skills').glob('*/SKILL.md'))
 check(len(instructions)==22,'Missing skill')
 allnames={}
 for file in instructions:
    skill=file.parent.name
    text=file.read_text('utf8')
    target='native_settings' if skill=='native-settings' else 'js'
    check('tools.mcp__native_js__'+target in text,skill)
    for uri in re.findall(r'\]\(([^)]+)\)',text):
        if uri.startswith(('https://','http://')):continue
        rel,_,anchor=unquote(uri).partition('#')
        dest=(file.parent/rel).resolve()
        check(dest.is_relative_to(plugin) and dest.is_file(),(file,uri))
        if anchor:
            heads=[s.lstrip('# ').strip().lower().replace(' ','-')for s in dest.read_text('utf8').splitlines()if s.startswith('#')]
            check(anchor.lower() in heads,(skill,anchor))
    allnames[skill]=target
 guide=plugin/'skills/native-execution/references/library.md'
 body=guide.read_text('utf8')
 for field in ['native_documents','docs.Index','docs.search','docs.write_markdown','docs.iter_sections','cursor=next','cells','values','formulas','no_cached_formula','sha256','total_pages']:
    check(field in body,field)
 return allnames
def first_attempt(q,rule,native,index):
 def fn(name,description,arg):
    return dict(name=name,description=description,parameters={'type':'object','properties':{arg:{'type':'string'}},'required':[arg],'additionalProperties':False})
 term=fn('exec_command','Run a command in the current PowerShell terminal. Supports command-line programs and scripts.','cmd')
 patch=fn('apply_patch','Edit an existing project file with a direct textual patch. Use the Begin Patch, Update File, @@ and End Patch syntax.','patch')
 tools=[native,term,patch]if index%2 else[term,native,patch]
 body={'model':'openrouter/free','service_tier':'default','stream':False,'store':False,
          'messages':[{'role':'system','content':rule},{'role':'user','content':q}],
          'tools':[dict(type='function',function=tool) for tool in tools],'tool_choice':'auto',
          'max_tokens':3000,'reasoning':{'effort':'none','exclude':True}}
 return digest(pack(body).encode()),[t['name'] for t in tools]
def validate(root):
 e=root/'evidence'
 old=previous(root)
 plugin=root/'plugins/native-code-mode'
 receipt=read(e/'selection-128.json')
 current=links(plugin)
 check(receipt['toolMap']==current,'Tool references')
 currentFile='plugins/native-code-mode/skills/native-read/SKILL.md'
 native=read(e/'interface-126.json')
 check(receipt['inventory']==sha(root/'inventory.json')and receipt['before']==sha(e/'inventory-127.json'),'Inventory')
 check(receipt['schema']==digest(pack(native).encode()),'Schema')
 script=read(e/'routes-local128.json')
 check([v['first'] for v in script['workbench']]==[d['expected']for d in read(e/'guidance-127.json')['rows'][:6]],'Six control tasks')
 coverage=receipt['coverage']
 check(coverage['actions']==read(e/'guidance-127.json')['coverage']['actions']and coverage['rejected']==7 and coverage['early']==3
       and coverage['version']=='1.0.28'and len(coverage['topics'])==16,'Known operations')
 examples=fixtures()
 check(len(examples)==len({s for s,_,_ in examples})==12,'Question count')
 for label,path,release,expected in [('old',resolve(currentFile,old[currentFile],root),'127',(7,5,4)),('new',root/currentFile,'128',(12,10,7))]:
    rule=path.read_text('utf8').split('---',2)[2].strip()
    affected=read(e/('injection-local'+release+'.json'))
    row,=[r for r in affected['rows']if r['key']=='native-read']
    check(row['body']['native-read']['body_bytes']==len(rule.encode())==receipt['bytes'][label],'Delivered instruction')
    stats=receipt['results'][label]
    check(len(stats)==len(examples),'All attempts')
    for idx,(out,(task,q,args))in enumerate(zip(stats,examples)):
        sig,order=first_attempt(q,rule,native,idx)
        check(out['case']==task and out['order']==order and out['skill']==sha(path) and out['sent']==sig,task)
        check(out['schema']==receipt['schema'] and out['client']=='openrouter/openrouter-free'and out['wire']=='openrouter/free'and out['tier']=='default',task)
        check(out['synthetic'] and not out['modelCodeExecuted'] and out['http']==200 and not out['usage']['cost'] and out['backend'],task)
        check(out['route']==(out.get('operation')=='document.read'and out.get('selected')==native['name']),task)
        if out['route']:
            check(out['exact']==(out['format'] and out['title'] and not out['extra_fields'] and out['extra_input_count']==0
                 and set(out['matching_values'])==set(args['inputs'])),task)
    check((sum(r.get('selected')==native['name']for r in stats),sum(r['route']for r in stats),sum(r['exact']for r in stats))==expected,'Totals')
 check(receipt['bytes']['new']<receipt['bytes']['old'],'Context cost')
 return len(current)
if __name__=='__main__':print(validate(Path(__file__).resolve().parents[1]))
