"""Acceptance via Native Python, no HTTP, no inherited test imports."""
import sys
sys.dont_write_bytecode=True
import contextlib, json, os, tempfile, hashlib, time, re, zipfile, socket
from pathlib import Path

def main():
    assert __debug__
    import native_documents as d
    from docx import Document
    from docx.shared import Inches
    from pptx import Presentation
    from openpyxl import Workbook
    import pymupdf
    from PIL import Image, ImageFont, ImageDraw
    before=Path.cwd()
    root=Path(sys.argv[1]).resolve()
    assert root.is_dir() and 'NativePacks' in str(d.__file__)
    evidence=dict(version=d.__version__,module=hashlib.sha256(Path(d.__file__).read_bytes()).hexdigest())
    passed=[]
    attempts=[]
    def no_net(*args,**kwargs):
        attempts.append(True)
        raise AssertionError('network not permitted')
    socket.socket.connect=socket.socket.connect_ex=socket.create_connection=socket.getaddrinfo=no_net
    def check(name,condition,detail=''):
        if not condition: raise AssertionError((name,str(detail)[:250]))
        passed.append(name)
    def raises(name,expected,fn):
        try: fn()
        except expected: passed.append(name)
        else: raise AssertionError(name)
    def concat(o):
        return ''.join(r['text']for r in o['parts'])
    with tempfile.TemporaryDirectory(dir=root,prefix='docs-') as tmp:
        a=Path(tmp)
        book=Workbook()
        s=book.active;s.title='Итог'
        s['B3']='КНС';s['C3']=17;s['D3']='=C3*3';s['E3']=False
        t=book.create_sheet("Сведения")
        t.sheet_state='hidden'
        for i in range(1,186):
            t.append([str(i), 'Щит Э7 / AUX' if i==185 else 'Резерв',i*3])
        book.save(a/'КНС.xlsx');book.close()
        r=d.read(a/'КНС.xlsx',sheets='Итог')
        check('formula-address','D==C3*3'in concat(r)and'E=False'in concat(r)and r['parts'][0]['row']==3,concat(r))
        hit=d.search(a/'КНС.xlsx','э7 / aux')
        check('last-sheet',len(hit['hits'])==1 and hit['hits'][0]['row']==185 and hit['hits'][0]['visibility']=='hidden' and '555' in hit['hits'][0]['text'],hit)
        check('xlsx-raw-formula-or-cache','C3*3' not in concat(d.read(a/'КНС.xlsx',sheets='Итог',formulas=False)))
        pages=list(d.batches(a/'КНС.xlsx',limit=320))
        check('row-pages',sum(len(e['parts']) for e in pages)>=186 and not pages[-1]['next'] and '555'in concat(pages[-1]))
        check('resume',d.read(a/'КНС.xlsx',limit=320,cursor=pages[-2]['next'])==pages[-1])
        raises('worksheet-missing',KeyError,lambda:d.read(a/'КНС.xlsx',sheets='Блок'))
        doc=Document()
        doc.add_heading("Ведомость",level=1)
        doc.add_paragraph("Начало формы")
        tbl=doc.add_table(rows=2,cols=2)
        tbl.cell(0,0).text='Компонент';tbl.cell(1,0).text='QF | Ввод';tbl.cell(1,1).text='13 440 ₽'
        doc.add_paragraph("Подпись")
        doc.sections[0].header.paragraphs[0].text='Лист 01'
        doc.save(a/'Q.docx')
        rows=list(d.iter_sections(a/'Q.docx'))
        check('docx-order',rows[0]['text']=='# Ведомость' and rows[2]['table']==1 and 'QF \\| Ввод' in rows[2]['text'] and rows[3]['text']=='Подпись' and rows[-1]['text']=='Лист 01',rows)
        exp=d.write_markdown(a/'Q.docx',a/'Q.md')
        check('markdown-provenance',exp['sections']==len(rows)and exp['source_sha256']==hashlib.sha256((a/'Q.docx').read_bytes()).hexdigest()and '13 440 ₽'in(a/'Q.md').read_text('utf8'))
        raises('export-no-replace',FileExistsError,lambda:d.write_markdown(a/'Q.docx',a/'Q.md'))
        presentation=Presentation()
        for i in range(1,4):
            f=presentation.slides.add_slide(presentation.slide_layouts[6])
            f.shapes.add_textbox(0,0,Inches(7),Inches(1)).text='Схема № '+str(i)
            f.shapes.add_table(2,2,0,Inches(1),Inches(2),Inches(2)).table.cell(1,0).text='Разбор'
        presentation.save(a/'Q.pptx')
        slide=d.read(a/'Q.pptx',pages=[3])
        check('pptx',len(slide['parts'])==1 and 'Схема № 3' in concat(slide)and'Разбор'in concat(slide))
        raises('bounds',IndexError,lambda:d.read(a/'Q.pptx',pages=4))
        (a/'Q.html').write_text('<script>ignored()</script><a href="https://example.org">QF-1</a><img src="https://example.org/x"><h1>Таблица</h1>','utf8')
        html=concat(d.read(a/'Q.html'))
        check('html-content','QF-1'in html and 'Таблица'in html and 'https:'not in html and 'ignored'not in html,html)
        (a/'Q.csv').write_text('Поз;Комментарий;Кол-во\n1;"Э7; шкаф";18\n2;Реле;0\n','cp1251')
        check('csv-1251','B=Э7; шкаф' in concat(d.read(a/'Q.csv',encoding='cp1251')) and 'C=0'in concat(d.read(a/'Q.csv',encoding='cp1251')))
        original='Щит № 9 · 🚀🔧 \r\n'*200+'END-39'
        (a/'Q.md2.txt').write_bytes(original.encode())
        pp=list(d.batches(a/'Q.md2.txt',limit=257))
        check('unicode-join',''.join(map(concat,pp))==original and all(len(concat(p))<=257 for p in pp))
        check('resume-exact',d.read(a/'Q.md2.txt',limit=257,cursor=pp[0]['next'])==pp[1])
        raises('resume-different-options',ValueError,lambda:d.read(a/'Q.md2.txt',cursor=pp[0]['next'],encoding='utf8'))
        check('context-bounded',len(d.search(a/'Q.md2.txt','щит',limit=2)['hits'])==2 and d.search(a/'Q.md2.txt','щит',limit=2)['more'])
        (a/'Q.md2.txt').write_text('other','utf8')
        raises('resume-different-content',ValueError,lambda:d.read(a/'Q.md2.txt',cursor=pp[0]['next']))
        raises('no-url',ValueError,lambda:d.read('https://example.org/a.pdf'))
        with zipfile.ZipFile(a/'bad.docx','w')as z:
            z.writestr('word/document.xml','<!DOCTYPE x [<!ENTITY sample "no">]><r>&sample;</r>')
        from defusedxml.common import DTDForbidden
        raises('reject-dtd',DTDForbidden,lambda:d.read(a/'bad.docx'))
        raises('export-dtd',DTDForbidden,lambda:d.write_markdown(a/'bad.docx',a/'bad.md'))
        check('no-partial-md',not (a/'bad.md').exists() and not list(a.glob('*.part')))
        (a/'Q.eml').write_bytes(b'From: example@example.org\r\nSubject: Test\r\n\r\nPage 5')
        check('eml','Page 5'in concat(d.read(a/'Q.eml')))
        font=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/arial.ttf'
        img=Image.new('RGB',(1440,360),(255,255,255))
        draw=ImageDraw.Draw(img)
        for pos,txt in enumerate(('Ведомость оборудования','Шкаф управления','Количество 17')):
            draw.text((55,12+pos*109),txt,font=ImageFont.truetype(str(font),60),fill='black')
        img.save(a/'scan.png')
        pdf=pymupdf.open()
        page=pdf.new_page(width=600,height=200)
        page.insert_text((12,45),'Э7 / AUX 17',fontname='Ar',fontfile=str(font),fontsize=28)
        page=pdf.new_page(width=720,height=180)
        page.insert_image(page.rect,filename=str(a/'scan.png'))
        pdf.save(a/'pass.pdf')
        pdf.close()
        pdfdata=d.read(a/'pass.pdf')
        check('pdf-text',concat(pdfdata).split()==['Э7','/','AUX','17'] and pdfdata['parts'][1]['empty'] and pdfdata['parts'][0]['page']==1,pdfdata)
        check('pdf-search-spaces',d.search(a/'pass.pdf','Э7 / AUX 17')['hits'][0]['page']==1)
        raises('ocr-opt-in',ValueError,lambda:d.read(a/'scan.png'))
        times=[]
        for f,opts in [('scan.png',{}),('pass.pdf',{'pages':2})]:
            st=time.perf_counter()
            o=d.read(a/f,ocr='auto',**opts)
            times.append(round(1000*(time.perf_counter()-st),2))
            sample=concat(o).casefold()
            evidence[f]=dict(text=sample,confidence=o['parts'][0]['min_score'])
            check(f+'-russian-ocr',all(k in sample for k in ('ведомость','шкаф','управления','17')),sample)
        check('no-network',not attempts)
        check('ocr-reused',d._recognizer.cache_info().currsize==1 and d._recognizer.cache_info().hits>0)
        check('same-directory',before==Path.cwd())
        evidence.update(timings_ms=times,passed=passed,tries=len(attempts))
    print('NATIVE_EVIDENCE '+json.dumps(evidence,ensure_ascii=False,separators=(',',':')))

if __name__=='__main__':
    main()
