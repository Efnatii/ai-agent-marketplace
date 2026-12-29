"""A single offline drawing board for a pinned compilation. Contains only data from the selected build."""
import base64,gzip,json
from hashlib import sha256
from .common import ROOT,home,stem,export_file,ensure
from . import atlas

def b64(content):return base64.b64encode(content).decode('ascii')
def pack(data):
    body=json.dumps(data,ensure_ascii=False,separators=(',',':'),allow_nan=False,sort_keys=True).encode('utf-8')
    return b64(gzip.compress(body,compresslevel=3,mtime=0))
def view(name,b):
    from .panel import engine_hash,state
    it=b['editor']['intent']
    _,ref,_,drift,_=state(name,b['revision'])
    registry=it['registry']
    summary=b['summary']
    body={k:b['results'][k]for k in b['results']}
    equipment=atlas.view()
    model=dict(name=name,revision=b['revision'],build=b['build'],identity=b['identity'],engine=b['engine'],at=b['at'],
        current=not drift and b['engine']==engine_hash() and state(name)[1]==ref,drift=drift,
        fingerprint=ref['fingerprint'],summary=summary,proof=b['proof'],data=body,
        records=registry['records'],criteria=registry['criteria'],source=registry['source'],
        modules=it['modules'],parents=it['parents'],settings=it['settings'])
    glyphs=atlas.pack('symbols')['symbols']
    ui=ROOT/'ui'
    tpl=(ui/'panel.html').read_text('utf8')
    for k,v in [('STYLE',(ui/'panel.css').read_text('utf8')),('ICON',b64((ROOT/'assets/icon.svg').read_bytes())),
                ('MODEL',pack(model)),('PARTS',pack(equipment['cards'])),('GLYPHS',pack(glyphs)),('CODE',(ui/'panel.js').read_text('utf8'))]:
        token='@@'+k+'@@'
        ensure(tpl.count(token)==1,'Ошибка шаблона представления '+k)
        tpl=tpl.replace(token,v)
    blob=tpl.encode('utf-8')
    result=sha256(blob).hexdigest()
    filename=stem(name)+' · '+result[:10]+'.html'
    path=export_file(home()/filename,blob)
    return dict(path=path,sha256=result,identity=b['identity'],current=model['current'],revision=b['revision'],
                build=b['build'],size=len(blob),sections=len(body),symbols=len(glyphs),cards=len(equipment['cards']),manufacturing=False)
