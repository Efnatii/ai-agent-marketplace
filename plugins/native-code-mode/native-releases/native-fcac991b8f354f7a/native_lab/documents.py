"""Local document extraction, evidence, comparisons and impact. Never opens a URL or runs Office code."""
import collections, difflib, io, json, os, re, unicodedata, zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import quote
from .store import clean,digest,filehash,integer,jsonbytes,name,path_of,stamp,text
from .tables import number as dec

MODEL=4
SUFFIXES={'.xlsx','.xlsm','.pdf','.html','.htm','.docx','.txt','.csv','.md','.png','.jpg','.jpeg','.tif','.tiff','.bmp','.webp'}
TOKENS=re.compile(r'(?<![\w])(?:[=+−-]?(?:QF|QS|QFD|Q|KM|KV|KA|KT|FU|HL|SB|XT|TA|TV|SA|XP|PE|КМ|КЛ|ЩСН|ЩР|ШУ|ВВГ(?:НГ)?|АПВ|КВВГ|W|M|X|F|A|K|К|T|ВЛ|ШР|L|XT|ВА|АВ|ТП|РП|ТА|ТТ|КБ|КП|АК|ПВ|РЗА)[-.:]?\d+(?:[-./:]\w+)*)(?![\w])',re.I)
CABLE=re.compile(r'\b(?:[А-ЯЁA-Z]{0,3}(?:ВВГ|КГ|ПВС|ВБШв|КПС|СИП|ВБбШв|UTP|NYM)[\w()\-]*\s*)?\d{1,3}\s*[xх×]\s*\d+(?:[.,]\d+)?(?:\s*мм[²2])?',re.I)
LINK=re.compile(r'(?:см\.?\s*|на\s+)?(?:лист[ае]?|л\.|стр\.|поз\.|sheet|page)\s*№?\s*\d+(?:[.\-/]\d+)*',re.I)
CLASS={'основная надпись':r'разраб\.?|пров\.?|н\.?\s*контр|утв\.?|стадия\s+лист|формат\s+а[0-4]|инв\.?\s*№',
 'кабельный журнал':r'кабельн\w*\s+журнал|марка кабеля|откуда|куда|трасса|длина кабеля',
 'ведомость':r'ведомост|спецификац|артикул|наименование|кол[-.]?во|обозначение|количество|перечень элемент',
 'схема':r'схема|однолинейн|соединен[ий]|принципиальн',
 'расчёт':r'расч[её]т|нагрузк|мощност|потери напряжения',
 'предложение':r'коммерческ\w*\s+предложен|\bКП\b|стоимость|цена|ндс|итого'}
LABEL={'позиция':'tag','поз':'tag','обозначение':'tag','обозначение аппарата':'tag','обозначение элемента':'tag','тэг':'tag','тег':'tag','поз обозначение':'tag','поз обозн':'tag','поз обозна чение':'tag','номер':'tag','кол во':'quantity','кол-во':'quantity','количество':'quantity','кол':'quantity','количество шт':'quantity','кол во шт':'quantity','шт':'quantity','qty':'quantity','наименование':'description','наименование оборудования':'description','тип':'type','модель':'type','марка':'model','характеристики':'specification','артикул':'article','арт':'article','код':'article','код производителя':'article','ед изм':'unit','ед':'unit','цена':'price','цена руб':'price','цена за ед':'price','сумма':'amount','стоимость':'amount','откуда':'from','куда':'to','длина':'length'}
def flat(value):
    return ' '.join(unicodedata.normalize('NFKC',str(value)).casefold().replace('ё','е').split())
def field(label):
    k=re.sub(r'[\W_]+',' ',flat(label)).strip()
    return LABEL.get(k,k)
def classify(s):
    tags=set();groups=set()
    for raw in TOKENS.findall(s):
        code=raw.upper()
        if '/' in code:
            pieces=code.split('/')
            # Only complete independently recognisable tags form a list.
            # Preserve terminal numbers and cable suffixes such as XT1/2.
            if all(TOKENS.fullmatch(piece) for piece in pieces):
                groups.add(code);tags.update(pieces)
                continue
        tags.add(code)
    return {'tags':sorted(tags),**({'grouped_tags':sorted(groups)}if groups else {}),
            'cables':sorted(set(CABLE.findall(s))),'crossrefs':sorted(set(LINK.findall(s))),
            'roles':[k for k,v in CLASS.items()if re.search(v,s,re.I)]}
def numbers(p,total):
    pages=p.get('pages')
    if pages is None:return range(1,total+1)
    if type(pages)is not list or not pages:raise ValueError('Нужен непустой массив номеров pages.')
    if len(set(pages))!=len(pages):raise ValueError('Номера страниц должны быть уникальными.')
    return [integer(k,1,total,'Страница')for k in pages]
def source_link(file,loc):
    link=file.as_uri()
    if loc.get('sheet'):
        sheet=loc['sheet'].replace("'","''")
        return link+"#"+quote("'"+sheet+"'!"+loc['cell'],safe="!'$:")
    if loc.get('page')and file.suffix.lower()=='.pdf':return link+'#page='+str(loc['page'])
    if loc.get('id'):return link+'#'+quote(loc['id'])
    return link
def pdf_box(rect):
    return [round(float(n),2)for n in rect]
def match(a,b):
    def tok(s):return collections.Counter(re.findall(r'\w+',flat(s)))
    aa,bb=tok(a),tok(b)
    return round(2*sum((aa&bb).values())/(sum(aa.values())+sum(bb.values())),4)if aa or bb else None
def doczip(path):
    with zipfile.ZipFile(path)as archive:
        info=archive.infolist()
        if len(info)>50000 or sum(f.file_size for f in info)>2*1024**3:raise ValueError('Документ слишком велик для распаковки.')
        if any(f.flag_bits&1 for f in info):raise ValueError('Документ защищён паролем.')
_atomic_ocr=None
def recognize(image):
    global _atomic_ocr
    if _atomic_ocr is None:
        from rapidocr import RapidOCR
        _atomic_ocr=RapidOCR(params={'EngineConfig.onnxruntime.intra_op_num_threads':2,'EngineConfig.onnxruntime.inter_op_num_threads':1})
    import numpy as np
    arr=np.asarray(image.convert('RGB'))[:,:,::-1].copy()
    data=_atomic_ocr(arr)
    if not data.txts:return []
    spans=[]
    for t,score,box in zip(data.txts,data.scores,data.boxes):
        spans.append((t,round(float(score),4),[float(x) for x in (*box.min(axis=0),*box.max(axis=0))]))
    return spans
def extract(path,p,verify=False):
    f=path_of(path);suffix=f.suffix.lower();blocks=[];issues=[];checks=[]
    before=filehash(f);method=p.get('ocr','auto' if suffix!='.pdf' else 'off')
    if method is True:method='always'
    if method is False:method='off'
    if method not in ('auto','always','off'):raise ValueError('Используйте ocr=auto, always или off.')
    if suffix not in SUFFIXES:raise ValueError('Для '+suffix+' нет локального экстрактора.')
    def add(k,s,loc,**extra):
        t=str(s or '').strip()
        if not t and not extra:return
        blocks.append({'kind':k,'text':t,'loc':loc,'ordinal':len(blocks)+1,**extra})
    def scan(image,i,scale=1,primary='',offset=(0,0)):
        if image.width*image.height>48000000:raise ValueError('Слишком крупное изображение. Выберите область.')
        rows=recognize(image);texts=[]
        for line,confidence,bb in rows:
            loc={'page':i,'box':[round(v/scale+offset[j%2],2)for j,v in enumerate(bb)],'unit':'pt'if suffix=='.pdf'else'px'}
            add('ocr',line,loc,confidence=confidence);texts.append(line)
            if confidence<0.84:issues.append({'page':i,'confidence':confidence,'type':'low_confidence','ordinal':len(blocks)})
        agreement=match(primary,' '.join(texts)) if primary else None
        rec={'page':i,'method':'ocr','lines':len(rows),'agreement':agreement,'image':digest(image.tobytes()),'pixels':[image.width,image.height]}
        if verify and not primary:
            from PIL import ImageOps
            second=recognize(ImageOps.autocontrast(image.convert('L')).resize((max(1,round(image.width*.82)),max(1,round(image.height*.82)))))
            rec['perturbation_agreement']=match(' '.join(texts),' '.join(t for t,_,_ in second))
            rec['independent']=False
            if (rec['perturbation_agreement']or 0)<.86:issues.append({'page':i,'type':'ocr_unstable'})
        if agreement is not None and agreement<.86:issues.append({'page':i,'type':'ocr_disagreement','agreement':agreement})
        if not texts:issues.append({'page':i,'type':'no_ocr_text'})
        checks.append(rec)
    total=1;pages=[1]
    if suffix in ('.xlsx','.xlsm'):
        import openpyxl
        doczip(f)
        book=openpyxl.load_workbook(f,read_only=True,keep_links=False,data_only=False)
        cached=openpyxl.load_workbook(f,read_only=True,keep_links=False,data_only=True)
        try:
            total=len(book.worksheets);pages=list(numbers(p,total))
            for i in pages:
                ws=book.worksheets[i-1];ds=cached[ws.title];rows=ws.iter_rows()
                for num,(row,vals)in enumerate(zip(rows,ds.iter_rows(values_only=True)),1):
                    columns=[];values=[];formulas={}
                    for col,c in enumerate(row):
                        if c.value is None:continue
                        formula=c.data_type=='f'
                        value=vals[col]if formula else c.value
                        if formula:
                            formulas[c.coordinate]=str(c.value)
                            if value is None:issues.append({'type':'no_cached_formula','sheet':ws.title,'cell':c.coordinate})
                        columns.append(c.coordinate)
                        values.append(clean(value))
                    if columns:
                        desc=' | '.join(str(x if x is not None else formulas.get(k,''))for x,k in zip(values,columns))
                        add('row',desc,{'page':i,'sheet':ws.title,'row':num,'cell':columns[0]},cells=columns,values=values,formulas=formulas)
            with zipfile.ZipFile(f)as archive:
                for part in archive.infolist():
                    if part.filename.startswith('xl/media/')and not part.is_dir():
                        add('image',part.filename,{'part':part.filename},bytes=part.file_size)
        finally:book.close();cached.close()
    elif suffix=='.pdf':
        import pymupdf as fitz
        with fitz.open(str(f)) as doc:
            if doc.needs_pass:raise ValueError('PDF защищён паролем.')
            total=len(doc);pages=list(numbers(p,total))
            headings=collections.defaultdict(list)
            for depth,title,number,*_ in doc.get_toc():headings[number].append((depth,title))
            if verify:
                from pypdf import PdfReader
                reader=PdfReader(str(f))
            for i in pages:
                pg=doc[i-1]
                for depth,title in headings[i]:add('heading',title,{'page':i},level=depth)
                for x0,y0,x1,y1,t,_,typ,*_ in pg.get_text('blocks',sort=True):
                    loc={'page':i,'box':pdf_box((x0,y0,x1,y1)),'unit':'pt'}
                    if typ==0:add('text',t,loc)
                for image in pg.get_image_info():
                    add('image','',{'page':i,'box':pdf_box(image['bbox']),'unit':'pt'},pixels=[image['width'],image['height']])
                content=pg.get_text().strip()
                if p.get('tables',True) and content:
                    try:
                        for n,table in enumerate(pg.find_tables().tables,1):
                            for number,(row,data) in enumerate(zip(table.rows,table.extract()),1):
                                add('row',' | '.join(v or'' for v in data),{'page':i,'box':pdf_box(row.bbox),'unit':'pt','table':n,'row':number},values=data)
                    except (ValueError,RuntimeError,AttributeError)as e:issues.append({'page':i,'type':'tables_failed','message':str(e)})
                if verify:
                    alt=reader.pages[i-1].extract_text()or''
                    agreement=match(content,alt)
                    checks.append({'page':i,'method':'PyMuPDF+pypdf','agreement':agreement,'chars':[len(content),len(alt)],'independent':True})
                    if agreement is not None and agreement<.94:issues.append({'page':i,'type':'extraction_disagreement','agreement':agreement})
                if method=='always' or method=='auto' and len(content)<16:
                    from PIL import Image
                    scale=min(2.5,(14000000/max(1,pg.rect.width*pg.rect.height))**.5)
                    pm=pg.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False,colorspace=fitz.csRGB)
                    scan(Image.frombytes('RGB',(pm.width,pm.height),pm.samples),i,scale,content)
                elif not content:issues.append({'page':i,'type':'no_text_layer'})
    elif suffix=='.docx':
        import docx
        doczip(f);word=docx.Document(f)
        from docx.text.paragraph import Paragraph
        from docx.table import Table
        for pos,item in enumerate(word.iter_inner_content(),1):
            if isinstance(item,Paragraph):
                style=item.style.name if item.style else ''
                add('heading'if style.lower().startswith(('heading','заголовок','title'))else'paragraph',item.text,{'part':pos},style=style)
                for eq in item._p.xpath('.//m:oMath'):
                    add('formula',''.join(eq.itertext()),{'part':pos},format='OMML')
            elif isinstance(item,Table):
                for i,row in enumerate(item.rows,1):
                    cells=[c.text for c in row.cells]
                    add('row',' | '.join(cells),{'table':pos,'row':i},values=cells)
        for rel in word.part.rels.values():
            if not rel.is_external and rel.reltype.endswith('/image'):
                media=rel.target_part
                add('image',str(media.partname),{'rel':rel.rId},mime=media.content_type,sha256=digest(media.blob))
    elif suffix in ('.html','.htm'):
        from bs4 import BeautifulSoup
        html=BeautifulSoup(f.read_bytes(),'html.parser')
        for s in html.select('script,style,noscript,iframe,object'):s.decompose()
        for i,tag in enumerate(html.select('title,h1,h2,h3,h4,h5,h6,p,li,pre,tr,img,math'),1):
            loc={'element':i,**({'id':tag['id']}if tag.get('id')else{})}
            if tag.name=='img':add('image',tag.get('alt',''),loc,source=str(tag.get('src',''))[:512])
            elif tag.name=='tr':
                cells=[a.get_text(' ',strip=True)for a in tag.find_all(['th','td'],recursive=False)]
                add('row',' | '.join(cells),{**loc,'table':len(tag.find_all_previous('table')),'row':1+len(tag.find_previous_siblings('tr'))},values=cells)
            elif tag.name=='math':add('formula',tag.get_text(),loc,format='MathML')
            elif not tag.find_parent('tr'):
                add('heading'if tag.name.startswith('h')or tag.name=='title'else'paragraph',tag.get_text(' ',strip=True),loc)
        if not blocks:add('text',html.get_text(' ',strip=True),{'element':1})
    elif suffix in ('.txt','.csv','.md'):
        lines=f.read_text(encoding=p.get('encoding','utf-8-sig')).splitlines()
        if suffix=='.csv':
            import csv
            for i,fields in enumerate(csv.reader(lines,delimiter=p.get('delimiter',',')),1):
                add('row',' | '.join(fields),{'row':i},values=fields)
        else:
            for i,line in enumerate(lines,1):add('heading'if line.lstrip().startswith('#')else'text',line,{'line':i})
    else:
        from PIL import Image,ImageOps
        with Image.open(f)as image:
            total=image.n_frames;pages=list(numbers(p,total))
            for i in pages:
                image.seek(i-1)
                add('image',f.name,{'page':i},pixels=list(image.size))
                if method!='off':scan(ImageOps.exif_transpose(image),i)
                else:issues.append({'type':'ocr_disabled','page':i})
    if filehash(f)!=before:raise ValueError('Источник изменился во время извлечения.')
    features=classify(f.stem+' '+'\n'.join(b['text']for b in blocks))
    return {'model':MODEL,'path':str(f),'hash':before,'format':suffix[1:],'pages':pages,'total_pages':total,'complete':len(pages)==total,
            'records':blocks,'count':len(blocks),'issues':issues,'checks':checks,'engineering':features}

def read_document(source,db,p):
    if type(source)is dict and 'ref'in source:
        if not db:raise ValueError('Область источника неизвестна.')
        d=db.value(source['ref'],256*1024**2)
        if type(d)is not dict or not d.get('records'):raise ValueError('Это не модель документа.')
        return d
    if type(source)is dict and 'records'in source:return source
    if isinstance(source,dict):return extract(source['path'],{**p,**source})
    return extract(source,p)
def rowmap(block):
    columns=block.get('cells')
    return dict(zip([re.sub(r'\d+$','',s)for s in columns] if columns else range(len(block['values'])),block['values']))
def structured(d,key,aliases):
    headers={};rows=[];where={};duplicates=[];orphans=[]
    for b in d['records']:
        if b['kind']!='row':continue
        loc=b['loc'];table=(loc.get('sheet'),loc.get('table'))
        r=rowmap(b);fields={k:aliases.get(field(v),field(v))for k,v in r.items()if v is not None and flat(v)}
        if key in fields.values():
            if len(set(fields.values()))!=len(fields):raise ValueError('Неоднозначные заголовки таблицы.')
            headers[table]=fields;continue
        if table not in headers or len(r)<2:continue
        record={k:r.get(i)for i,k in headers[table].items()}
        if record.get(key)is None or record[key]=='':orphans.append(loc);continue
        code=flat(record[key]);record[key]=code
        if code in where:duplicates.append({'key':code,'first':where[code],'again':loc})
        else:where[code]=loc;rows.append(record)
    return rows,where,duplicates,orphans
def compare_documents(p,db):
    from .tables import compare
    d,e=(read_document(p[k],db,p)for k in ('before','after'))
    key=field(p.get('key','tag'));aliases={field(k):field(v)for k,v in p.get('aliases',{}).items()}
    a,la,da,oa=structured(d,key,aliases)
    b,lb,dbad,ob=structured(e,key,aliases)
    proof=[{k:doc[k]for k in ('path','hash')if k in doc}for doc in (d,e)]
    if da or dbad:return {'ok':False,'issues':[{'type':'duplicate','before':da,'after':dbad}],'sources':proof}
    diff=compare(a,b,key)
    for row in diff['changed']:
        k=row['key'][0];row.update(before=la[k],after=lb[k])
    if not a and not b:
        from rapidfuzz import fuzz,process
        left=[x for x in d['records'] if x.get('text')]
        right=[x for x in e['records'] if x.get('text')]
        right_map=collections.defaultdict(list)
        for entry in right:right_map[flat(entry['text'])].append(entry)
        rest=[]
        for el in left:
            group=right_map.get(flat(el['text']))
            if group:group.pop();diff['unchanged']+=1
            else:rest.append(el)
        unused={i:item for i,item in enumerate(v for g in right_map.values()for v in g)}
        for old in rest:
            candidate=process.extractOne(flat(old['text']),{i:flat(x['text'])for i,x in unused.items()},scorer=fuzz.token_sort_ratio,score_cutoff=73)
            if not candidate:diff['removed'].append(old);continue
            _,score,i=candidate
            diff['changed'].append({'before':old,'after':unused.pop(i),'match':'suggestion','score':round(score,1)})
        diff['added']=list(unused.values());diff['mode']='paragraphs'
    else:diff['mode']='table'
    issues=[{'type':'missing_key','before':oa,'after':ob}] if oa or ob else []
    if bool(a)!=bool(b):issues.append({'type':'layout_mismatch'})
    return {**diff,'ok':not issues,'issues':issues,'sources':proof}
def engineering(p,db):
    from .tables import records,columns
    key=p.get('key','tag');quantity=p.get('quantity','quantity');price=p.get('price','price')
    lines=records(p['source'],db)
    if not isinstance(p.get('compare',[]),list):raise ValueError('Укажите в compare список полей для попарной проверки.')
    fields=columns(p.get('compare',['article','unit']),'compare')
    expected_amount=dec(p['expected_total']) if 'expected_total' in p else None
    if expected_amount is not None and not lines:raise ValueError('Нет строк для сопоставления с итогом.')
    evidence=p.get('evidence',[]);requirements=p.get('requirements',[])
    if isinstance(requirements,dict)and 'path'in requirements:
        d=read_document(requirements,db,p);requirements=d['engineering']['tags']
    if not isinstance(requirements,list):raise ValueError('Дайте обозначения или путь документа.')
    evidence=records(evidence,db)
    def map_rows(rs):
        grouped=collections.defaultdict(list)
        for row in rs:
            if row.get(key) is None or not str(row[key]).strip():raise ValueError('Не заполнено обозначение.')
            grouped[str(row[key]).strip().upper()].append(row)
        return grouped
    spec=map_rows(lines);cad=map_rows(evidence)
    errors=[];reports=[];amount=Decimal(0);all_prices=True
    if not spec and not cad and not requirements:errors.append({'type':'empty_source'})
    if any(type(t) not in (str,int) or not str(t).strip()for t in requirements):raise ValueError('Пустое обозначение требования.')
    expected={str(k).strip().upper()for k in requirements}
    if p.get('require_all') and not expected:
        raise ValueError('В контрольном документе нет обозначений для сверки.')
    for tag in sorted(set(spec)|set(cad)|expected):
        if p.get('require_all') and tag not in expected:
            errors.append({'tag':tag,'type':'missing_requirement'})
        record={'tag':tag,'sources':[]}
        for group,source in ((spec,'source'),(cad,'evidence')):
            if len(group.get(tag,[]))>1:errors.append({'tag':tag,'type':'duplicate_'+source})
            for row in group.get(tag,[]):record['sources'].append({'source':source,'row':row})
        if tag not in spec:errors.append({'tag':tag,'type':'missing_spec'});reports.append(record);continue
        if 'evidence'in p and tag not in cad:errors.append({'tag':tag,'type':'missing_evidence'})
        row=spec[tag][0]
        if tag in cad:
            other=cad[tag][0]
            for k in fields:
                if 'compare' not in p and k not in row and k not in other:continue
                absent=[s for s,candidate in (('source',row),('evidence',other))
                        if candidate.get(k) is None or not str(candidate[k]).strip()]
                if absent:errors.append({'tag':tag,'type':'missing_field','field':k,'sources':absent})
                elif row[k]!=other[k]:errors.append({'tag':tag,'type':k,'cad':other[k],'spec':row[k]})
        try:
            q=dec(row[quantity]);record['quantity']=str(q)
            if q<0:raise ValueError('Отрицательное количество')
            if tag in cad and q!=dec(other[quantity]):
                errors.append({'tag':tag,'type':'quantity','cad':other[quantity],'spec':row[quantity]})
            if price in row and row[price] is not None and str(row[price]).strip():
                cost=q*dec(row[price]);amount+=cost;record['amount']=str(cost)
            else:
                all_prices=False
                if expected_amount is not None:errors.append({'tag':tag,'type':'missing_price','field':price})
                elif price in row:errors.append({'tag':tag,'type':'invalid_value','reason':'Не заполнена цена.'})
        except (KeyError,ValueError,InvalidOperation)as exc:
            all_prices=False;errors.append({'tag':tag,'type':'invalid_value','reason':str(exc)})
        reports.append(record)
    if expected_amount is not None and all_prices and not errors and amount!=expected_amount:
        errors.append({'type':'total','expected':str(expected_amount),'actual':str(amount)})
    return {'ok':not errors,'issues':errors,'rows':reports,'count':len(reports),'quoted_total':str(amount)if all_prices and spec and not errors else None}
def document_op(op,p,db,ctx):
    if op.startswith('index.'):
        from .index import index_op
        return index_op(op,p,db)
    if op in ('document.read','document.verify'):res=extract(p['path'],p,op.endswith('verify'))
    elif op=='document.diff':res=compare_documents(p,db)
    elif op=='engineering.check':res=engineering(p,db)
    else:raise ValueError('Неизвестная операция документов.')
    if p.get('save'):
        res['object']=db.put(p['save'],jsonbytes(clean(res)),version=p.get('if_version',0),
          info={'operation':op,'hash':res.get('hash'),'path':res.get('path'),'sources':res.get('sources')})
    return res
