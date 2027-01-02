"""End-to-end local data checks. No network access, installer or live profile required."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode=True
from live61 import Host,accepted,raw_text,ROOT,PLUGIN
from operations61 import modules

QR_CREATE=r'''
import json,sys,segno
segno.make("local-4262",micro=False).save(sys.argv[1],kind="png",scale=6)
print(json.dumps({"written":True}))
'''
QR_DECODE=r'''
import json,sys,zxingcpp
from PIL import Image
with Image.open(sys.argv[1]) as pic:
    found=zxingcpp.read_barcode(pic)
    assert found and found.text=="local-4262"
print(json.dumps({"verified":True}))
'''
QR_JS=r'''
import {readFile} from "node:fs/promises";
import {PNG} from "pngjs";
import jsQR from "jsqr";
const im=PNG.sync.read(await readFile(process.argv.at(-1)));
const qr=jsQR(new Uint8ClampedArray(im.data),im.width,im.height);
if (qr?.data!=="local-4262") throw Error("Wrong QR value");
console.log(JSON.stringify({verified:true}));
'''
LINT=r'''
import json,subprocess,sys
probe=subprocess.run([sys.executable,"-m","ruff","check","--isolated","--no-cache","--no-fix","--select","F841","--output-format","json","-"],
    input="def items():\n    unused = 42\n    return 1\n",capture_output=True,encoding="utf8",timeout=10)
assert probe.returncode==1,probe.stderr[-160:]
issues=json.loads(probe.stdout)
assert len(issues)==1
print(json.dumps({"rule":issues[0]["code"],"line":issues[0]["location"]["row"]}))
'''
DIALECT=r'''
import json, sqlglot
matches=[name for name in ("duckdb","postgres") if sqlglot.parse("select 1",read=name)]
print(json.dumps({"candidates":matches}))
'''
SQL=r'''
import json
import sqlparse
import sqlglot
both="SELECT 'a;b' AS label; SELECT 42 AS qty;"
parts=sqlparse.split(both)
assert len(parts)==2 and "'a;b'" in parts[0]
pretty=sqlparse.format(parts[0],reindent=True,indent_width=4)
assert "'a;b'" in pretty
result=sqlglot.transpile("select 42::integer as qty",read="postgres",write="duckdb")
assert len(result)==1 and "42" in result[0] and "qty" in result[0]
print(json.dumps({"statements":len(parts),"transpiled":True}))
'''
MEDIA=r'''
import av,json
from pathlib import Path
from tempfile import TemporaryDirectory
from fractions import Fraction
with TemporaryDirectory() as folder:
    path=Path(folder)/'sample.mp4'
    with av.open(str(path),'w') as output:
        track=output.add_stream('mpeg4',rate=12)
        track.cctx.width,track.cctx.height,track.cctx.pix_fmt=96,64,'yuv420p'
        for i in range(24):
            frame=av.VideoFrame(96,64,'yuv420p')
            frame.pts=i
            for plane in frame.planes:plane.update(bytes([128])*plane.buffer_size)
            for packet in track.encode(frame):output.mux(packet)
        for packet in track.encode():output.mux(packet)
    with av.open(str(path)) as src:
        s=src.streams.video[0]
        assert (s.cctx.width,s.cctx.height)==(96,64) and s.average_rate==Fraction(12,1)
        duration=s.duration*s.time_base
        assert duration==2,(duration,s.duration,s.time_base)
        print(json.dumps({"seconds":float(duration),"fps":float(s.average_rate),"size":[s.cctx.width,s.cctx.height]}))
'''
PS=r'''
$ErrorActionPreference='Stop'
$local=Get-Process -Id $PID
if ($local.Id -ne $PID -or $local.WorkingSet64 -le 0) {throw 'process'}
if (-not (Get-Service | Select-Object -First 1)) {throw 'services'}
if (-not (Get-Command -Name Get-WinEvent -CommandType Cmdlet)) {throw 'events'}
[Console]::WriteLine('{"self":true,"services":true,"eventQuery":true}')
'''
BROWSER=r'''
const {chromium}=await import('playwright');
const browser=await chromium.launch({headless:true,executablePath:process.argv[1]});
try {
    const ctx=await browser.newContext({offline:true,javaScriptEnabled:false});
    const page=await ctx.newPage();
    await page.setContent('<style>@page {size: A4} h1 {color:green}</style><h1>Print 62</h1>');
    const bytes=await page.pdf({preferCSSPageSize:true});
    if(bytes.toString("ascii",0,5)!=="%PDF-"||bytes.length<1000)throw Error("PDF");
    console.log(JSON.stringify({pdf:true,bytes:bytes.length}));
} finally {await browser.close()}
'''

def main(home,choices,out,packages=None):
    import pymupdf
    from importlib.metadata import version
    if not __debug__:raise RuntimeError('Run without -O')
    lab=Path(home).resolve(strict=True)
    picked=json.loads(Path(choices).read_bytes())
    assert (lab/'.release61-lab').read_text('utf8').strip()=='synthetic-61'
    assert not (lab/'auth.json').exists() and not (lab/'state_5.sqlite').exists()
    result={'inventory':hashlib.sha256((ROOT/'inventory.json').read_bytes()).hexdigest()}
    assert result['inventory']==picked['inventory']
    checked=('sqlparse','av','segno','zxing-cpp','ruff','sqlglot')
    for pkg in checked:
        assert picked[pkg]['version']==version(pkg) and picked[pkg]['launch']=={'language':'python'}
    result['shared']={k:picked[k]['version'] for k in checked}
    with tempfile.TemporaryDirectory(prefix='local62-',dir=lab.parent) as folder,modules(lab),Host(lab,work=folder) as c:
        w=c.chat()
        result['active']=accepted(c.call(w,op='profile',inputs={'limit':0}))['connection']['active']
        assert result['active']['version']==json.loads((PLUGIN/'plugin.json').read_bytes())['version']
        def plan(query,project=False):
            req=accepted(c.call(w,title='Подобрать инструмент',op='help',inputs={'query':query,'project':project}))
            assert not req.get('projectError') and req.get('selection'),(query,req.get('field'))
            return req['selection']
        def cell(title,route,source,args=None):
            run=dict(route['launch'])
            if args is not None:run.update(mode='isolated',args=args)
            r=c.done(w,title=title,code=source,timeout_ms=90000,**run)
            state=r.get('structuredContent',{})
            if state.get('exit_code'):
                raise AssertionError((title,state.get('stderr',{}).get('text','')[-650:],raw_text(r)[-240:]))
            s=accepted(r)
            assert s.get('exit_code')==0 and s['state']!='running'
            return json.loads(raw_text(r).strip().splitlines()[-1])
        ps=plan('Получить список служб Windows и их идентификаторы')
        assert ps['language']=='powershell'
        result['system']=cell('Проверить чтение системных сведений',ps,PS)
        assert all(result['system'].values())
        # An arbitrary .pth is intentionally not an authority for package
        # discovery. Import the same versions through the isolated interpreter.
        sql=picked['sqlparse']
        result['sql']=cell('Проверить границы выражений SQL',sql,SQL)
        assert result['sql']['statements']==2
        media=picked['av']
        result['video']=cell('Сверить частоту и длительность синтетического видео',media,MEDIA)
        assert result['video']['seconds']==2
        browser=plan('Печать HTML в PDF со стилями через Chromium',True)
        assert browser['name']=='playwright' and browser.get('browser',{}).get('executablePath')
        result['html']=cell('Печатать тестовую страницу без подключения к сети',browser,BROWSER,[browser['browser']['executablePath']])
        assert result['html']['pdf'] is True
        print('Windows, SQL, video and HTML passed',flush=True)
        source=Path(folder)/'fixture.pdf'
        with pymupdf.open() as pdf:
            page=pdf.new_page(width=560,height=140)
            page.insert_text((35,95),'TEST 4262',fontsize=62)
            raster=page.get_pixmap(matrix=pymupdf.Matrix(2,2)).tobytes('png')
        with pymupdf.open() as pdf:
            page=pdf.new_page(width=560,height=140)
            page.insert_image(page.rect,stream=raster)
            assert not page.get_text().strip()
            pdf.save(source)
        original=hashlib.sha256(source.read_bytes()).digest()
        def document(inputs,path=source):
            r=c.done(w,title='Прочитать синтетическую страницу',op='document.read',inputs={'path':str(path),**inputs})
            s=accepted(r)
            d=s.get('result')
            if not isinstance(d,dict):d=json.loads(raw_text(r))
            assert d.get('complete') and d.get('total_pages')==1,(list(d),str(d)[:220])
            return d
        without=document({'ocr':'off'})
        assert not any(r.get('text') for r in without['records'])
        selected=plan('Извлечь текст из сканированного PDF')
        assert selected['op']=='document.read' and selected['launch']['inputs']=={'ocr':'auto'}
        data=document(selected['launch']['inputs'])
        read=[r for r in data['records'] if r['kind']=='ocr']
        assert any('4262' in r['text'] for r in read),read
        assert all(r['loc']['page']==1 and 'box' in r['loc'] for r in read)
        assert original==hashlib.sha256(source.read_bytes()).digest()
        result['ocr']={'without':0,'with':len(read),'digits':'4262','locations':True,'unchanged':True}
        photo=Path(folder)/'label.png'
        photo.write_bytes(raster)
        image=plan('Прочитай текст с изображения label.png')
        assert image['launch']=={'op':'document.read','inputs':{'ocr':'auto'}}
        pixels=document(image['launch']['inputs'],photo)
        labels=[r for r in pixels['records'] if r['kind']=='ocr' and '4262' in r['text']]
        assert labels and all('box' in r['loc'] for r in labels)
        assert photo.read_bytes()==raster
        result['png']={'digits':'4262','locations':True,'unchanged':True}
        print('PDF and PNG OCR readback passed',flush=True)
        barcode=Path(folder)/'code.png'
        args=[str(barcode)]
        assert cell('Создать проверочный QR',picked['segno'],QR_CREATE,args)=={'written':True}
        before=barcode.read_bytes()
        assert cell('Проверить декодирование QR',picked['zxing-cpp'],QR_DECODE,args)=={'verified':True}
        node=(Path(packages).resolve(strict=True) if packages else Path(sys.executable).resolve().parents[2])/'node'
        assert (node/'node_modules/jsqr/package.json').is_file() and (node/'node_modules/pngjs/package.json').is_file()
        query=plan('Декодировать QR из PNG на Node.js',str(node))
        assert query['name']=='jsqr' and query['launch']['language']=='node'
        assert cell('Проверить декодирование в Node.js',query,QR_JS,args)=={'verified':True}
        assert before==barcode.read_bytes()
        result['qr']={'generated':'segno','verified':['zxing-cpp','jsqr'],'unchanged':True}
        result['lint']=cell('Найти неиспользуемую переменную',picked['ruff'],LINT)
        assert result['lint']=={'rule':'F841','line':2}
        result['dialect']=cell('Проверить неоднозначный SQL',picked['sqlglot'],DIALECT)
        assert result['dialect']=={'candidates':['duckdb','postgres']}
        print('QR, Ruff and ambiguous SQL passed',flush=True)
    with Path(out).open('x',encoding='utf-8',newline='\n') as f:
        json.dump(result,f,indent=2,ensure_ascii=False)
        f.write('\n')
if __name__=='__main__':main(*sys.argv[1:])
