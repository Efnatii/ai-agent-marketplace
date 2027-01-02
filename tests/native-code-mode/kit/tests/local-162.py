"""End-to-end local data checks. No network access, installer or live profile required."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode=True
from live61 import Host,accepted,raw_text,ROOT,PLUGIN
from operations61 import modules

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

def main(home,choices,out):
    import pymupdf
    from importlib.metadata import version
    if not __debug__:raise RuntimeError('Run without -O')
    lab=Path(home).resolve(strict=True)
    picked=json.loads(Path(choices).read_bytes())
    assert (lab/'.release61-lab').read_text('utf8').strip()=='synthetic-61'
    assert not (lab/'auth.json').exists() and not (lab/'state_5.sqlite').exists()
    result={'inventory':hashlib.sha256((ROOT/'inventory.json').read_bytes()).hexdigest()}
    assert result['inventory']==picked['inventory']
    for pkg in ('sqlparse','av'):
        assert picked[pkg]['version']==version(pkg) and picked[pkg]['launch']=={'language':'python'}
    result['shared']={k:picked[k]['version'] for k in ('sqlparse','av')}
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
        def document(inputs):
            r=c.done(w,title='Прочитать синтетическую страницу',op='document.read',inputs={'path':str(source),**inputs})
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
        print('OCR readback passed',flush=True)
    with Path(out).open('x',encoding='utf-8',newline='\n') as f:
        json.dump(result,f,indent=2,ensure_ascii=False)
        f.write('\n')
if __name__=='__main__':main(*sys.argv[1:])
