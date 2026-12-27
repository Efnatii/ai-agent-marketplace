"""Bounded widget channel. The model gets a compact receipt. Pages are calculated in the original sandbox."""
import json,io,base64,math,mimetypes,re
from pathlib import Path
from .store import clean,digest,filehash,integer,jsonbytes,name,path_of
MAX=82*1024
KINDS={'table','sql','json','gallery','pdf','diff','error','timeline','mesh','trace','source'}
def thumbnail(image,maximum=32000):
    from PIL import Image,ImageOps
    img=ImageOps.exif_transpose(image)
    if img.width*img.height>48000000:raise ValueError('Укажите меньшую область.')
    if img.mode!='RGB':
        background=Image.new('RGB',img.size,'white')
        if img.mode=='RGBA':background.paste(img,mask=img.getchannel('A'))
        else:background.paste(img.convert('RGB'))
        img=background
    bound=1200
    while bound>=70:
        out=img.copy();out.thumbnail((bound,bound),Image.Resampling.LANCZOS)
        b=io.BytesIO();out.save(b,'JPEG',quality=78,optimize=True)
        if b.tell()<=maximum:return 'data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode()
        bound=int(bound*.75)
    raise ValueError('Выберите меньше изображений для одного просмотра.')
def pdf_page(d):
    import pymupdf as fitz
    from PIL import Image
    f=path_of(d['path']);h=filehash(f)
    if d.get('hash',h)!=h:raise ValueError('Изменился исходный PDF.')
    with fitz.open(str(f))as pdf:
        idx=integer(d.get('page',1),1,len(pdf),'Номер страницы')
        pg=pdf[idx-1]
        boxes=[]
        for b in d.get('boxes',[]):
            if len(b)!=4 or not all(math.isfinite(n)for n in b):raise ValueError('Укажите прямоугольник.')
            boxes.append(fitz.Rect(b))
        if d.get('query'):boxes.extend(pg.search_for(d['query']))
        scale=min(2,1400/max(pg.rect.width,pg.rect.height))
        pix=pg.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csRGB,alpha=False)
        rects=[]
        for b in boxes[:250]:
            r=b*pg.rotation_matrix
            rects.append([round(n/(pg.rect.width if i%2==0 else pg.rect.height),6)for i,n in enumerate([r.x0,r.y0,r.x1,r.y1])])
        return {'path':str(f),'hash':h,'page':idx,'pages':len(pdf),'boxes':rects,'hits':len(boxes),
                'uri':thumbnail(Image.frombytes('RGB',(pix.width,pix.height),pix.samples),41500)}
def gallery(items):
    from PIL import Image
    if not isinstance(items,list)or not 1<=len(items)<=16:raise ValueError('Выберите от 1 до 16 изображений.')
    out=[]
    for name_ in items:
        f=path_of(name_)
        with Image.open(f)as image:out.append({'name':f.name,'path':str(f),'uri':thumbnail(image,46000//len(items))})
    return {'images':out}
def mesh(frame):
    if isinstance(frame,dict)and 'path'in frame:
        f=path_of(frame['path'])
        if f.suffix.lower() not in ('.obj','.stl','.ply'):raise ValueError('Поддерживаются OBJ, STL и PLY.')
        import trimesh
        geo=trimesh.load_mesh(str(f),skip_materials=True,process=False)
        frame={'vertices':geo.vertices.tolist(),'faces':geo.faces.tolist()}
    vv=frame['vertices'];ff=frame.get('faces',frame.get('triangles'))
    if not vv or len(vv)>1000000 or not ff:raise ValueError('Для сетки нужны точки и грани.')
    if any(len(v)!=3 or not all(type(x)in(int,float)and math.isfinite(x)for x in v)for v in vv):raise ValueError('Нужны трёхмерные координаты.')
    if any(not 3<=len(f)<=128 or any(type(i)is not int or i<0 or i>=len(vv)for i in f) for f in ff):raise ValueError('Неверные индексы вершин.')
    # For a very large mesh select whole faces uniformly and remap vertex indices.
    ids={};lines=[];stride=max(1,math.ceil(len(ff)/350))
    for face in ff[::stride]:
        if len(ids)+len(face)>1050:break
        lines.append([ids.setdefault(i,len(ids))for i in face])
    return {'vertices':[[round(x,6)for x in vv[i]]for i in ids],'faces':lines,'total':len(ff),'sampled':len(lines)<len(ff)}
def window(d,p,db):
    from . import tables as t
    page=integer(p.get('start',0),0,2**53-1,'Начало')
    chunk=integer(p.get('limit',32),1,100)
    if isinstance(d,dict)and 'ref'in d:
        ref=d['ref']
        if not isinstance(ref,dict)or not ref.get('hash')or not ref.get('version'):raise ValueError('Нужна полная ссылка с версией и хешем.')
        q={'ref':ref};key=p.get('sort')
        table,meta=t.load(q,db,window=None if key else(page,chunk))
        if key:
            if key not in table.column_names:raise ValueError('Нет этого столбца.')
            table=table.sort_by([(key,'descending'if p.get('desc')else'ascending')])
        data=t.display(table,start=page,limit=chunk,total=meta.get('total'),base=page if 'total'in meta else 0)
        data['ref']=ref
    else:
        rows=d if isinstance(d,list)else d['rows']
        if not isinstance(rows,list)or not all(type(x)is dict for x in rows):raise ValueError('Передайте rows или ref.')
        a=list(rows)
        if p.get('sort'):a.sort(key=lambda x:x[p['sort']],reverse=bool(p.get('desc')))
        cols=list(dict.fromkeys(k for row in a for k in row))
        data={'columns':cols,'rows':a[page:page+chunk],'start':page,'total':len(a),'count':len(a[page:page+chunk])}
    for key in ('plan','inputs','lineage'):
        if type(d)is dict and key in d:data[key]=d[key]
    return data
def focus_source(d):
    """Only the server-signed path, locator and exact file version are used on a view request."""
    f=path_of(d['path']);loc=d['loc']
    if not isinstance(d.get('hash'),str)or filehash(f)!=d['hash']:raise ValueError('Источник изменился. Обновите индекс.')
    if f.suffix.lower()=='.pdf':
        box=loc.get('box')if loc.get('unit')=='pt'else None
        src=pdf_page({'path':str(f),'page':loc['page'],'hash':d['hash'],'boxes':[box]if box else[]})
        result={'kind':'pdf','data':src}
    elif f.suffix.lower()in('.xlsx','.xlsm'):
        import openpyxl
        from openpyxl.utils import coordinate_to_tuple,get_column_letter
        book=openpyxl.load_workbook(f,read_only=True,data_only=False,keep_links=False)
        try:
            ws=book[loc['sheet']]
            row,col=coordinate_to_tuple(loc['cell'])
            if not 1<=row<=1048576 or not 1<=col<=16384:raise ValueError('Неверная ячейка.')
            cells=[];start=max(1,row-2);left=max(1,col-2)
            for n,values in enumerate(ws.iter_rows(min_row=start,min_col=left,max_row=min(row+2,1048576),max_col=min(col+2,16384),values_only=True),start):
                cells.append([{'id':get_column_letter(j)+str(n),'value':clean(v)}for j,v in enumerate(values,left)])
            if not any(item['id']==loc['cell']for line in cells for item in line):
                raise ValueError('Ячейка отсутствует в источнике.')
            result={'kind':'sheet','cells':cells,'sheet':ws.title,'cell':loc['cell']}
        finally:book.close()
    else:raise ValueError('Нет просмотра этого формата.')
    if filehash(f)!=d['hash']:raise ValueError('Файл изменился во время чтения.')
    return {'path':str(f),'hash':d['hash'],'location':result}
def view(p,db,ctx):
    kind=p.get('kind','json');d=p.get('data')
    if kind not in KINDS:raise ValueError('Неподдерживаемое представление.')
    if kind in ('table','sql'):v=window(d,p,db)
    elif kind=='pdf':v=pdf_page(d)
    elif kind=='source'and isinstance(d,dict)and d.get('focus') is True:v=focus_source(d)
    elif kind=='gallery':v=gallery(d)
    elif kind=='mesh':v=mesh(d)
    elif isinstance(d,dict)and 'ref'in d and len(d)==1:v=db.value(d['ref'])
    else:v=d
    if kind=='timeline':
        for node in (v.get('trace',[])if type(v)is dict else v):
            if any(not isinstance(node.get(k),(float,int))or not math.isfinite(node[k])or node[k]<0 for k in ('ms','start')):raise ValueError('Передайте длительность и начало, мс.')
    result={'kind':kind,'title':str(p.get('title',''))[:120],'data':clean(v)}
    if p.get('save'):
        result['object']=db.put(name(p['save']),jsonbytes(result),version=p.get('if_version',0),info={'operation':'view','kind':kind})
    return result
def report(data):
    d=data['data']
    r={'kind':data['kind'],'title':data['title'],'bytes':len(jsonbytes(d))}
    if isinstance(d,dict):
        r.update({k:d[k]for k in ('count','start','total','ref','page','pages','hits','path','hash','sampled','plan_ms','ok')if k in d})
        if 'images'in d:r['images']=len(d['images'])
        if 'trace'in d:r['events']=len(d['trace'])
    if data.get('object'):r['object']=data['object']
    return r
def build(op,value,ctx,p,receipt):
    if op=='view':
        out=dict(value)
        if ctx.get('viewKey') and out['kind']in ('table','sql','pdf'):out['key']=ctx['viewKey']
    elif op in ('query','table.page','table.write','calc.page','engineering.check'):
        out={'kind':'sql'if op=='query'else'table','data':clean(value)}
    elif op in ('table.diff','document.diff','recipe.parameters'):
        out={'kind':'diff','data':clean(value)}
    elif op in ('object.trace','calc.update','document.read','document.verify','index.source','index.impact','index.search'):
        out={'kind':'trace','data':clean(value)}
    elif op in ('recipe.run','recipe.resume','recipe.test') or 'original'in receipt:
        out={'kind':'json','data':clean(value)}
    else:return None
    if receipt.get('original'):out['original']=receipt['original']
    if len(jsonbytes(out))<MAX:return out
    d=out.get('data')
    if isinstance(d,dict):
        for k in ('rows','records','changes','trace','matches'):
            if isinstance(d.get(k),list):
                d=dict(d);out['data']=d;out['windowed']=True
                out['items']=len(d[k]);n=min(len(d[k]),40)
                while n:
                    d[k]=d[k][:n]
                    if len(jsonbytes(out))<MAX:
                        if k=='rows':d['count']=len(d[k])
                        return out
                    n//=2
    return {'kind':'json','data':receipt,'windowed':True} if len(jsonbytes(receipt))<MAX-100 else None
