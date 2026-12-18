"""Offline checks for the CLI and the user-visible MCP replies. No external API or persisted user content."""
from pathlib import Path
import tempfile,unittest,subprocess,sys,hashlib
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_v4 import invoke,body,SCRIPT
class TestField(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.target=self.root/'maket.txt'
        self.target.write_bytes(b'First edition')
        self.original=self.target.read_bytes()
        self.h=hashlib.sha256(self.original).hexdigest()
        self.archive=str(self.root/'Review.my_antislop')
    def file(self,name,txt):
        f=self.root/name
        f.write_bytes(txt.encode('utf-8-sig'))
        return f
    def test_isolated_help(self):
        q=subprocess.run([sys.executable,'-I','-B',str(SCRIPT/'measurements.py'),'--help'],cwd=self.root,capture_output=True,timeout=20,check=True)
        for word in ('route','viewport','CSV'):self.assertIn(word,q.stdout.decode('utf-8'))
    def check_cli(self,mode,plan,obs,expect):
        a,b=self.file('scope.csv',plan),self.file('evidence.csv',obs)
        q=subprocess.run([sys.executable,'-I','-B',str(SCRIPT/'measurements.py'),mode,a.name,b.name,self.target.name],cwd=self.root,capture_output=True,timeout=20)
        self.assertEqual(q.returncode,expect,(q.stdout+q.stderr).decode('utf-8','replace'))
        self.assertTrue(q.stdout)
        self.assertFalse(q.stdout.lstrip().startswith(b'{'))
        self.assertFalse(Path(self.archive).exists())
        return q.stdout.decode('utf-8')
    def test_path(self):
        plan='id,start,end\nX,A,C\n';h=self.h
        good=f'sha256,id,step,start,end\n{h},X,2,B,C\n{h},X,1,A,B\n'
        self.check_cli('route',plan,good,0)
        self.assertIn('Разрыв',self.check_cli('route',plan,good.replace('2,B,C','2,D,C'),1))
        self.check_cli('route',plan,good.replace('2,B,C','2,B,D'),1)
        self.check_cli('route',plan,good.replace(',2,',',1,'),1)
        self.target.write_bytes(b'Second edition')
        self.check_cli('route',plan,good,1)
    def test_visible(self):
        plan='view,id,width,height,min_text_px,fit\nA,ok,320,640,14,both\n'
        obs='sha256,view,id,width,height,left,top,right,bottom,client_width,client_height,scroll_width,scroll_height,text_px\n'+self.h+',A,ok,320,640,230,10,320,50,90,40,90,40,14\n'
        self.check_cli('viewport',plan,obs,0)
        for edited in (obs.replace('10,320,','10,321,'),obs.replace('40,90,40','40,100,40'),obs.replace(',14\n',',13.99\n'),obs.replace(',14\n',',NaN\n')):
            self.check_cli('viewport',plan,edited,1)
    def test_mcp_scope(self):
        result=invoke(self.root,[('check_answer',dict(answer='A\nB',line_count=2,expected_items=['A','B'],actual_items=['B','A']))])[0]
        msg=body(result).lower()
        self.assertFalse(result['isError'])
        self.assertIn('списк',msg)
        self.assertIn('файл',msg)
        self.assertNotIn('все заданные условия соблюдены',msg)
    def test_mcp_delivery(self):
        self.file('scope.csv','id,start,end\nX,A,C\n')
        self.file('evidence.csv',f'sha256,id,step,start,end\n{self.h},X,1,A,B\n{self.h},X,2,B,C\n')
        steps=[
            dict(op='create',goal='Проверь непрерывность маршрута.',requirements=[dict(key='X',property='route',target='target',source='plan',place='Route X')]),
            dict(op='capture',role='source',key='plan',file='scope.csv'),
            dict(op='accept',key='plan',receipt_step=2,place='Sheet X',reason='Approved reference'),
            dict(op='capture',role='result',key='target',file=self.target.name,needs=['plan']),
            dict(op='issue',key='X',place='Route X',text='Проверь все стыки',criterion='Участки образуют путь',needs=['plan','target'],test=dict(mode='route',source='plan',target='target'),expert='graph'),
            dict(op='capture',role='proof',key='measured',file='evidence.csv',covers=['X'],needs=['target']),
            dict(op='check',key='X',proof='measured')]
        start=('case_write',dict(archive=self.archive,op='batch',actor='Control',token='first',revision=0,steps=steps))
        query=('case_read',dict(archive=self.archive,op='preflight'))
        result,verdict=invoke(self.root,[start,query])
        self.assertFalse(result['isError'],body(result))
        self.assertIn('по переданным измерениям',body(verdict).lower())
        sealed=('case_write',dict(archive=self.archive,op='seal',actor='Control',token='second',revision=len(steps),note='Принимаю проверенную версию'))
        self.target.write_bytes(b'Different file')
        self.assertTrue(invoke(self.root,[sealed])[0]['isError'])
        self.target.write_bytes(self.original)
        result=invoke(self.root,[sealed])[0]
        self.assertFalse(result['isError'],body(result))
    def mixed(self):
        steps=[dict(op='create',goal='Проверь схему и форму в двух местах.',requirements=[
            dict(key='net',place='Линия',property='route',target='out',source='ref'),
            dict(key='view',place='Экран',property='viewport',target='ui',source='needed')])]
        for key,source,target,place,criterion,mode in [
                ('net','ref','out','Линия','Проверь все стыки пути','route'),
                ('view','needed','ui','Экран','Проверь читаемость кнопки на телефоне','viewport')]:
            self.file(source+'.csv','Input '+source)
            self.file(target+'.txt','Output '+target)
            steps.append(dict(op='capture',role='source',key=source,file=source+'.csv'))
            steps.append(dict(op='accept',key=source,receipt_step=len(steps),place=place,reason='Agreed input'))
            steps.append(dict(op='capture',role='result',key=target,file=target+'.txt',needs=[source]))
            steps.append(dict(op='issue',key=key,place=place,text=criterion,criterion=criterion,needs=[source,target],test=dict(mode=mode,source=source,target=target)))
        r=invoke(self.root,[('case_write',dict(op='batch',archive=self.archive,actor='Test',token='create',revision=0,steps=steps))])[0]
        self.assertFalse(r['isError'],body(r))
    def test_plan_specific(self):
        self.mixed()
        a,b=invoke(self.root,[('case_read',dict(op='plan',archive=self.archive,**f)) for f in ({'limit':1},{'key':'net'})])
        self.assertIn('**net**',body(a))
        self.assertNotIn('**view**',body(a))
        for word in ('route','(graph)','Источник метода','Как заметить пропуск','https://','Граница'):
            self.assertIn(word,body(b))
    def test_order_and_stop(self):
        self.mixed()
        opts=dict(archive=self.archive,focus_only=True,remarks=['Экран. Проверь читаемость кнопки на телефоне','Линия. Проверь все стыки пути'])
        a,b=invoke(self.root,[('review',dict(task=t,**opts)) for t in ('Проверь все замечания.','Стоп. Не продолжай.')])
        self.assertTrue('1. view ·' in body(a) and '2. net ·' in body(a),body(a))
        self.assertIn('Остановка',body(b))
        self.assertNotIn('1. view',body(b))
    def test_verdict_is_not_paginated(self):
        self.mixed()
        r=invoke(self.root,[('case_read',dict(archive=self.archive,op='preflight',limit=1,offset=i)) for i in [0,1,39]])
        for p in r:
            self.assertIn('Выпуск пока не подтверждён',body(p))
            self.assertIn('0 из 2',body(p))
        self.assertIn('offset 1',body(r[0]))
        self.assertIn('За концом списка',body(r[2]))
if __name__=='__main__':unittest.main()
