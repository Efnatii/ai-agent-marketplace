"""Offline release exercises. This script uses only its own temporary directory."""
from pathlib import Path
import tempfile,unittest,subprocess,sys,json,hashlib
BASE=Path(__file__).resolve().parents[1]
SCRIPT=BASE/"skills/anti-slop/scripts"
def invoke(root,calls):
    stream=[dict(jsonrpc="2.0",id=0,method="initialize",params=dict(protocolVersion="2025-11-25")),dict(jsonrpc="2.0",id=1,method="tools/list")]
    stream.extend(dict(jsonrpc="2.0",id=i+2,method="tools/call",params={"name":name,"arguments":args}) for i,(name,args) in enumerate(calls))
    q=subprocess.run([sys.executable,"-I","-B","-u",str(SCRIPT/"tools_server.py")],cwd=root,input=b''.join(json.dumps(x).encode()+b'\n' for x in stream),capture_output=True,timeout=60,check=True)
    records=[json.loads(line)['result'] for line in q.stdout.splitlines()]
    assert len(records)==len(stream)
    assert records[0]['serverInfo']['version']==json.loads((BASE/'.codex-plugin/plugin.json').read_bytes())['version']
    items={t["name"]:t for t in records[1]["tools"]}
    assert len(items)==11 and all(t['annotations']['readOnlyHint']==(k!='case_write') for k,t in items.items())
    return records[2:]
def body(r):
    assert "structuredContent" not in r and len(r["content"])==1
    s=r['content'][0]['text']
    assert s.startswith('**')
    return s
class TestV4(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.archive=str(self.root/'Review.my_antislop')
    def write(self,op,revision,token,**kw):
        return "case_write",dict(archive=self.archive,op=op,revision=revision,token=token,actor='Tester',**kw)
    def read(self,op,**kw):
        return "case_read",dict(archive=self.archive,op=op,**kw)
    def begin(self):
        (self.root/'master.txt').write_bytes('А-01'.encode('utf-8'))
        (self.root/'actual.txt').write_bytes(b'A-01')
        return self.write("batch",0,'first',steps=[
            dict(op='create',goal='Проверить идентичность обозначений',requirements=[dict(key='текст',place='Строка 1',target='файл',property='copy',source='источник')]),
            dict(op='capture',role='source',key='источник',file='master.txt'),
            dict(op='accept',receipt_step=2,key='источник',place='Контрольный образец',reason='Выбран для проверки'),
            dict(op='capture',key='файл',role='result',file='actual.txt',needs=['источник']),
            dict(op='issue',key='текст',text='Буква из другого алфавита',criterion='Проверить полное совпадение',place='Строка 1',test=dict(mode='copy',target='файл',source='источник'),needs=['источник','файл']),
            dict(op='check',key='текст')])
    def test_roundtrip(self):
        first=self.begin()
        a,b=invoke(self.root,[first,first])
        self.assertIn('U+0410',body(a));self.assertIn('U+0041',body(a))
        self.assertIn('уже сохранена',body(b))
        state,decision,observation,route,hold=invoke(self.root,[self.read('resume'),self.read('basis',key='текст'),self.read('lessons'),('review',dict(task='Продолжи с последнего места',archive=self.archive)),self.read('preflight')])
        self.assertIn('редакция 6',body(state));self.assertIn('master.txt',body(decision))
        self.assertIn('U+0410',body(observation));self.assertIn('Буква из другого алфавита',body(route))
        self.assertIn('пока не подтверждён',body(hold))
        (self.root/'actual.txt').write_bytes('А-01'.encode('utf-8'))
        out=invoke(self.root,[
            self.write('capture',6,'newfile',key='файл',file='actual.txt',role='result',needs=['источник']),
            self.write('check',7,'checked',key='текст'),
            self.read('preflight'),
            self.write('seal',8,'version',note='Проверено содержимое поставки'),
            self.write('promote',9,'take',key='вид',receipt=7,reason='По решению тестового владельца',place='Проверка 1',scope='Форма кода',exception='Не переносить номер'),
            self.read('examples'),self.read('lessons'),self.read('audit')])
        self.assertFalse(any(x.get("isError") for x in out))
        self.assertIn('условия выполнены',body(out[2]));self.assertIn('Не переносить номер',body(out[5]))
        self.assertIn('прошла',body(out[6]));self.assertIn('10',body(out[7]))
        (self.root/'actual.txt').write_bytes(b'changed')
        stale,ref=invoke(self.root,[self.read('preflight'),self.read('examples')])
        self.assertIn("Содержимое изменилось",body(stale))
        self.assertIn(hashlib.sha256('А-01'.encode()).hexdigest(),body(ref))
    def test_atomicity(self):
        initial=self.begin()
        bad=self.write('batch',6,'second',steps=[dict(op='decision',key='язык',place='п. 1',reason='Явно выбран',text='Русский'),dict(op='capture',key='вход',role='source',file='../external.txt')])
        a,b,c,d,e=invoke(self.root,[initial,bad,self.read('audit'),self.read('show',key='язык'),self.write('batch',6,'first',steps=[dict(op='cancel',key='текст',reason='Другое решение')])])
        self.assertTrue(b['isError'] and d['isError'] and e['isError']);self.assertIn('редакция 6',body(c));self.assertIn('отменены',body(b))
    def test_conflict(self):
        a,b,c=invoke(self.root,[self.begin(),self.write('issue',6,'one',key='один',text='Есть буква',place='1',criterion='Содержит символ',test=dict(mode='contains',value='А',target='файл'),needs=['файл']),self.write('issue',7,'two',key='два',text='Нет буквы',place='1',criterion='Без символа',test=dict(mode='absent',value='А',target='файл'),needs=['файл'])])
        self.assertFalse(a['isError'] or b['isError'])
        self.assertTrue(c['isError']);self.assertIn('Взаимоисключающие',body(c))
    def test_library(self):
        x,y,z,d,e,f,g=invoke(self.root,[("library",dict(id="https://doi.org/10.1162/tacl_a_00638")),("experts",dict(ids=['ports'])),("library",dict(expert='ports',limit=1)),("library",dict(query='Lost in the Middle',limit=1)),("references",dict(ids=['FIX'])),("library",dict(topic='memory',focus='strong',limit=1,output_format='raw')),("experts",dict(task='Как проверить папку с образцами без регистрации в деле?',ids=['exemplar']))])
        self.assertIn('2024.tacl-1.9',body(x));self.assertIn('переходы',body(y));self.assertIn('KiCad',body(z));self.assertIn('2024.tacl-1.9',body(d))
        self.assertIn('https://arxiv.org/abs/2310.01798',body(e))
        self.assertGreater(f['structuredContent']['total'],10);self.assertIn('Свойства эталона',body(g))
    def test_instruction_from_empty_folder(self):
        folder=self.root/'Пример'
        cmd=[sys.executable,'-I','-B','scripts/check_example.py',str(folder)]
        initial=subprocess.run(cmd,cwd=SCRIPT.parent,capture_output=True,timeout=45)
        self.assertEqual(initial.returncode,0,initial.stderr.decode('utf-8','replace'))
        self.assertIn('Отказ подтверждён',initial.stdout.decode('utf-8'))
        master=folder/'Основание.txt'
        self.assertEqual(master.read_bytes(),'Шкаф 1, А-01'.encode())
        self.assertEqual((folder/'Результат.txt').read_bytes(),master.read_bytes())
        self.archive=str(folder/'Копия.my_antislop')
        state,lessons=invoke(self.root,[self.read('preflight'),self.read('lessons')])
        self.assertIn('условия выполнены',body(state))
        self.assertIn('прошла',body(lessons))
        snapshot={p.name:hashlib.sha256(p.read_bytes()).digest() for p in folder.iterdir()}
        again=subprocess.run(cmd,cwd=SCRIPT.parent,capture_output=True,timeout=45)
        self.assertNotEqual(again.returncode,0)
        self.assertEqual(snapshot,{p.name:hashlib.sha256(p.read_bytes()).digest() for p in folder.iterdir()})
    def test_missing_contract(self):
        start=self.begin()
        del start[1]['steps'][0]['requirements']
        (self.root/'actual.txt').write_bytes('А-01'.encode())
        a,b,c,d,e,f,g=invoke(self.root,[start,self.read('preflight'),self.write('seal',6,'premature',note='Проверка'),
              self.write('contract',6,'declared',requirements=[dict(key='текст',place='Строка 1',target='файл',property='copy',source='источник')],reason='Оригинал задания',place='Строка 1'),
              self.write('check',7,'again',key='текст'),self.read('requirements'),self.write('seal',8,'approved',note='Проверено полное совпадение')])
        self.assertTrue(c['isError']);self.assertIn('contract',body(b))
        self.assertFalse(any(x['isError'] for x in (a,b,d,e,f,g)))
        self.assertIn('текст',body(f))
    def test_selected_basis(self):
        for chosen,want in [('дом',True),('экспорт',False)]:
            self.archive=str(self.root/(chosen+'.my_antislop'))
            for k,t in [('дом','А1'),('экспорт','A1'),('итог','А1')]:
                (self.root/(k+'.txt')).write_bytes(t.encode())
            steps=[dict(op='create',goal='Точная копия из выбранного файла',requirements=[dict(key='метка',target='итог',place='Лист',property='copy',source='дом',decision='выбор')])]
            for k in ['дом','экспорт']:
                steps.append(dict(op='capture',role='source',key=k,file=k+'.txt'))
                steps.append(dict(op='accept',receipt_step=len(steps),key=k,place='Входы',reason='Файл принят'))
            steps.extend([dict(op='decision',key='выбор',source=chosen,needs=[chosen],covers=['метка'],text='Основание для листа. Уточнение. ',reason='Указание',place='Лист'),
                dict(op='capture',role='result',key='итог',file='итог.txt',needs=['дом','выбор']),
                dict(op='issue',key='метка',text='Сверить обозначение',criterion='Точное совпадение',place='Лист',needs=['дом','выбор','итог'],test=dict(mode='copy',target='итог',source='дом')),
                dict(op='check',key='метка')])
            a,b,c=invoke(self.root,[self.write('batch',0,'begin',steps=steps),self.read('preflight'),self.write('seal',len(steps),'end',note='Проверка основания')])
            self.assertFalse(a['isError'],body(a))
            self.assertEqual('условия выполнены' in body(b),want)
            self.assertEqual(not c['isError'],want)
    def test_joined_values(self):
        (self.root/'input.csv').write_bytes(b'Code,Unit,Qty,Price\nA,m,2,10\nB,kg,3,20\n')
        props=dict(fields=['Code','Unit','Qty','Price'],source='source',target='output',unique=True,numeric=['Qty','Price'])
        for suffix,rows,expected in [('ok','B,kg,3,20.0\nA,m,2.00,10\n',True),('swap','B,m,2,10\nA,kg,3,20\n',False),('dup','A,m,2,10\nA,kg,3,20\n',False)]:
            self.archive=str(self.root/(suffix+'.my_antislop'))
            (self.root/'output.csv').write_bytes(('Code,Unit,Qty,Price\n'+rows).encode())
            steps=[dict(op='create',goal='Сохрани связь полей с кодом',requirements=[dict(key='relation',place='CSV',property='related_rows',**props)]),
                   dict(op='capture',role='source',key='source',file='input.csv'),
                   dict(op='accept',key='source',receipt_step=2,reason='Условие',place='Вход'),
                   dict(op='capture',role='result',key='output',file='output.csv',needs=['source']),
                   dict(op='issue',key='relation',place='CSV',text='Позиции',criterion='Связь с кодом',needs=['source','output'],test=dict(mode='related_rows',**props)),
                   dict(op='check',key='relation')]
            a,b,c=invoke(self.root,[self.write('batch',0,'begin',steps=steps),self.read('preflight'),self.write('seal',6,'end',note='Контроль связей')])
            self.assertFalse(a['isError'],body(a))
            self.assertEqual('условия выполнены' in body(b),expected)
            self.assertEqual(not c['isError'],expected)
    def test_guide_and_context(self):
        tasks=[("experts",dict(guide=True)),("experts",dict(guide=True,ids=['patch'])),
               ("review",dict(task='Переведи подключение на 4G. Русский текст интерфейса не трогай.')),
               ("review",dict(task='За сколько сделать новую систему с нуля?')),
               ("review",dict(task='Проверь, что изменилось после нажатия кнопки.',specialists=['effect'])),
               ("review",dict(task='Сколько ещё осталось до релиза?')),
               ("review",dict(task='Стоп, работу прекрати.')),
               ("review",dict(task='Хватит ли места в шкафу для замены?')),
               ("experts",dict(ids=['patch'])),("library",dict(expert='patch',limit=1))]
        a,b,c,d,e,f,g,h,i,j=invoke(self.root,tasks)
        self.assertTrue(b['isError']);self.assertFalse(any(x['isError'] for x in (a,c,d,e,f,g,h,i,j)))
        self.assertIn('basis —',body(a));self.assertIn('episodes —',body(a));self.assertNotIn('read_report',body(a))
        self.assertIn('(channels)',body(c));self.assertNotIn('TR-01',body(c))
        self.assertIn('(estimate)',body(d));self.assertNotIn('DT-01',body(d))
        self.assertIn('(effect)',body(e));self.assertIn('SW-05',body(f))
        self.assertIn('Остановка',body(g));self.assertNotIn('Остановка',body(h))
        for r in (i,j):self.assertIn('2024.eacl-long.76.pdf#page=8',body(r))
if __name__=='__main__':unittest.main()
