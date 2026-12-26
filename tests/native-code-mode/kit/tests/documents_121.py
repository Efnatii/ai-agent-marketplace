"""End-to-end extraction with local renderers and independent comparisons."""
import unittest,sys,tempfile,json,os,hashlib,contextlib
from pathlib import Path
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
Q=Path(os.getenv('NATIVE_TEST_PLUGIN')or HERE.parent/'plugins/native-code-mode')
N,=(Q/'native-releases').iterdir()
sys.path.insert(0,str(N))
from native_lab import execute
from native_lab.documents import extract,read_document,classify
def book(p,changed=False,repeat=False):
    import openpyxl as x
    b=x.Workbook();w=b.active;w.title='Монтаж'if changed else'Ведомость'
    w.append(['Раздел 2'if changed else'Аппараты'])
    w.append(['Позиция','Артикул','Количество'if changed else'Кол-во','Цена, руб','Характеристики'])
    a=['QF1','S204-B10'if changed else'S201-B10',3 if changed else 2,650 if changed else 621,'10 A']
    other=['KM2','КТ-11',0,870,'0,4 кВ']
    for row in ([other,a]if changed else [a,other]):w.append(row)
    if repeat:w.append(a)
    w2=b.create_sheet('Расчёт');w2['G145']='=2*21'
    b.save(p);b.close()
def drawing(p):
    import pymupdf as pdf
    with pdf.open()as f:
        f.new_page().insert_text((55,90),'Schedule · see page 2')
        pg=f.new_page();pg.insert_text((55,90),'QF1  KM2  5x6  400 V',fontsize=18)
        f.set_toc([[1,'Scheme',2]])
        f.save(str(p))
def word(p):
    import docx
    d=docx.Document();d.add_heading('Основная надпись',1)
    d.add_paragraph('Разраб. Иванов. Стадия Лист. См. лист 2.')
    t=d.add_table(rows=1,cols=3)
    for k,v in enumerate(['Марка кабеля','Откуда','Куда']):t.rows[0].cells[k].text=v
    t.add_row()
    for k,v in enumerate(['ВВГнг 5х6','QF1','KM2']):t.rows[1].cells[k].text=v
    d.save(p)
def scan(p):
    from PIL import Image,ImageDraw,ImageFont
    im=Image.new('RGB',(700,147),'white')
    ft=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/arial.ttf'
    font=ImageFont.truetype(str(ft)if ft.is_file()else'DejaVuSans.ttf',64)
    ImageDraw.Draw(im).text((54,27),'TOTAL 12345',font=font,fill='black')
    im.save(p)
class Cases(unittest.TestCase):
    def setUp(self):
        self.base=tempfile.TemporaryDirectory();self.addCleanup(self.base.cleanup)
        self.root=Path(self.base.name)
        self.p=self.root/'КНС';self.p.mkdir()
    def do(self,op,**kw):
        return execute(dict(op=op,chat='c',policy='f',session='t',root=str(self.root/'db')),kw)
    def ix(self,action,**kw):return self.do('index.'+action,name='КНС',**kw)
    def test_pdf(self):
        f=self.p/'Схема.pdf';drawing(f)
        a=self.do('document.verify',path=str(f),pages=[2])
        self.assertFalse(a['complete']);self.assertEqual(a['total_pages'],2)
        self.assertEqual(a['checks'][0]['agreement'],1)
        self.assertTrue(any(b['loc'].get('box') for b in a['records']))
        self.assertIn('QF1',a['engineering']['tags'])
        with self.assertRaises(ValueError):extract(f,{'pages':[2,2]})
    def test_office(self):
        path=self.p/'Э7.docx';word(path)
        d=extract(path,{})
        self.assertIn('кабельный журнал',d['engineering']['roles'])
        self.assertIn('основная надпись',d['engineering']['roles'])
        self.assertIn('QF1',d['engineering']['tags'])
        self.assertTrue(any('5х6'in s for s in d['engineering']['cables']))
        self.assertTrue(d['engineering']['crossrefs'])
    def test_html(self):
        f=self.p/'лист.html';f.write_text('<meta charset="utf-8"><h2 id="u">ЩСН</h2><script>QF9</script><p>KA2</p><img alt="Монтаж" src="https://never.invalid/x">','utf8')
        self.ix('update',project=str(self.p))
        self.assertEqual(self.ix('search',query='QF9')['matches'],[])
        self.assertTrue(self.ix('search',query='ЩСН')['matches'][0]['url'].endswith('#u'))
        self.assertEqual(self.ix('search',query='KA2')['matches'][0]['text'],'KA2')
    def test_excel_diff(self):
        f=self.p/'до.xlsx';g=self.p/'после.xlsx';book(f);book(g,True)
        a=self.do('document.read',path=str(f),save='original')
        self.assertEqual(a['records'][-1]['formulas']['G145'],'=2*21')
        self.assertEqual(a['issues'][0]['type'],'no_cached_formula')
        d=self.do('document.diff',before={'ref':a['object']['ref']},after=str(g))
        self.assertEqual([x['key']for x in d['changed']],[['qf1']])
        self.assertEqual(set(d['changed'][0]['fields']),{'price','article','quantity'})
        self.assertEqual(d['unchanged'],1)
        book(g,True,True)
        self.assertFalse(self.do('document.diff',before=str(f),after=str(g))['ok'])
    def test_text(self):
        a,b=self.p/'a.md',self.p/'b.md'
        a.write_text('Уставка автомата QF1 по току 10 A\nУсловие 1','utf8')
        b.write_text('Условие 1\nУставка автомата QF1 по току 12 A','utf8')
        res=self.do('document.diff',before=str(a),after=str(b))
        self.assertEqual(res['changed'][0]['match'],'suggestion')
        self.assertEqual(res['unchanged'],1)
    def test_index(self):
        f=self.p/'Ведомость.xlsx';g=self.p/'Схема.pdf'
        book(f);drawing(g)
        a=self.ix('update',project=str(self.p))
        self.assertEqual(len(a['updated']),2)
        b=self.ix('update',project=str(self.p))
        self.assertEqual(b['unchanged'],2);self.assertEqual(b['generation'],1)
        x=self.ix('search',query='QF1')['matches'];self.assertEqual(len(x),2)
        r=next(i for i in x if i['path']==f.name)
        self.assertTrue(self.ix('source',id=r['id'],cell='C3')['url'].endswith('!C3'))
        r2=next(i for i in x if i['path']==g.name)
        self.assertTrue(self.ix('source',id=r2['id'])['url'].endswith('#page=2'))
        book(f,True)
        with self.assertRaises(ValueError):self.ix('source',id=r['id'])
        update=self.ix('update',project=str(self.p),paths=[f.name])
        self.assertEqual(update['updated'],[f.name])
        self.assertEqual(len(self.ix('impact',tags=['QF1'])['affected']),2)
        with self.assertRaises(KeyError):self.ix('source',id=r['id'])
        self.assertEqual(self.ix('source',id=r2['id'])['loc']['page'],2)
        with self.assertRaises(ValueError):self.ix('update',project=str(self.p),paths=[str(Path(__file__))])
        g.unlink();self.assertEqual(self.ix('update',project=str(self.p))['removed'],[g.name])
        self.assertEqual(len(self.ix('search',query='QF1')['matches']),1)
    def test_reconcile(self):
        f=self.p/'Схема.pdf';drawing(f)
        a=[{'tag':'QF1','quantity':2,'price':'1,54'},{'tag':'KM2','quantity':0,'price':'2'}]
        opts={'source':a,'evidence':[dict(x)for x in a],'requirements':{'path':str(f)}}
        resp=self.do('engineering.check',**opts)
        self.assertEqual(resp['quoted_total'],'3.08',str(resp))
        opts['evidence'][0]['quantity']=1
        self.assertFalse(self.do('engineering.check',**opts)['ok'])
        opts['evidence'].pop()
        self.assertIsNone(self.do('engineering.check',**opts)['quoted_total'])
    def test_missing_on_drawing(self):
        a=[{'tag':'QF1','quantity':2,'price':'1,54'},{'tag':'KM2','quantity':0,'price':'2'}]
        opts={'source':a,'requirements':['QF1'],'require_all':True}
        result=self.do('engineering.check',**opts)
        self.assertFalse(result['ok'])
        self.assertEqual(result['issues'],[{'tag':'KM2','type':'missing_requirement'}])
        self.assertIsNone(result['quoted_total'])
        with self.assertRaises(ValueError):
            self.do('engineering.check',**dict(opts,requirements=[]))
    def test_scan(self):
        f=self.p/'штамп.png';scan(f)
        d=self.do('document.verify',path=str(f),ocr=True)
        self.assertIn('12345',' '.join(b['text']for b in d['records']))
        self.assertIn('perturbation_agreement',d['checks'][0]);self.assertFalse(d['checks'][0]['independent'])
if __name__=='__main__':unittest.main(verbosity=2)
