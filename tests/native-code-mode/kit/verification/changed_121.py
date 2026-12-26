"""Repeatable document task, no source documents, credentials, LLM or network required.
Run from an empty directory argument. The returned JavaScript is for a client's Code Mode.
"""
from pathlib import Path
import hashlib,json,os,sys
N=300
A={1,42,299};B={42,130,245,299}
DIFF=sorted(A^B)
def filename(i):return f'panel-{i:03}.pdf'
def check(b,msg):
    if not b:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def pack(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def generate(out):
    import pymupdf as pdf
    check(not out.exists(),'Укажите новую папку.')
    out.mkdir(parents=True)
    for d in ['documents','v0','v1']: (out/d).mkdir()
    hashes=[{},{}]
    for i in range(1,N+1):
        for v in ([0,1] if i in DIFF else [0]):
            tag='QF771' if i in (A,B)[v]else'QF772'
            with pdf.open() as p:
                p.new_page().insert_text((54,62),f'Board {i:03}\nSee AUX on the next page. QF7710 must not match.')
                page=p.new_page()
                page.insert_text((44,87),f'Panel {i:03} circuit AUX / {tag} / 16 A')
                page.insert_text((44,132),f'Cable {i:03} 5x6 see schedule')
                payload=p.tobytes(no_new_id=True,deflate=False,garbage=4)
            if not v:(out/'documents'/filename(i)).write_bytes(payload)
            if i in DIFF:(out/('v'+str(v))/filename(i)).write_bytes(payload)
            hashes[v][filename(i)]=sha(payload)
            if i not in DIFF:hashes[1][filename(i)]=sha(payload)
    (out/'inputs.json').write_text(pack(hashes),'utf-8')
    return hashes
def set_inputs(out,v):
    check(v in (0,1),'Некорректная серия')
    hashes=json.loads((out/'inputs.json').read_bytes())
    for i in DIFF:
        f=out/'documents'/filename(i)
        check(f.resolve()==f and sha(f.read_bytes())in {t[f.name]for t in hashes},'Источник изменён')
        desired=out/('v'+str(v))/filename(i)
        check(sha(desired.read_bytes())==hashes[v][f.name],'Не тот вход')
        f.write_bytes(desired.read_bytes())
    check({f.name:sha(f.read_bytes()) for f in (out/'documents').glob('*.pdf')}==hashes[v],'Состав изменился')
    return [[filename(i),2,hashes[v][filename(i)]] for i in sorted((A,B)[v])]
# The older release can use a plain script or keep an explicitly written cache in its Python REPL.
CODE=r'''from pathlib import Path
import json,re,hashlib,pymupdf
folder=Path(FOLDER)
count=0
hits=[]
if 'documents_121' not in globals() or not REUSE:
    documents_121={}
for f in sorted(folder.glob('*.pdf')):
    buf=f.read_bytes()
    sig=hashlib.sha256(buf).hexdigest()
    entry=documents_121.get(f.name)
    if entry is None or entry[0]!=sig:
        count+=1
        with pymupdf.open(stream=buf,filetype='pdf')as pdf:
            entry=(sig,[(page.number+1,page.get_text())for page in pdf])
        documents_121[f.name]=entry
    for page,t in entry[1]:
        if re.search(r'\bQF771\b',t):
            hits.append([f.name,page,sig])
print(json.dumps(dict(hits=hits,parsed=count)))'''
def scripts(arm,folder,storage,initial):
    check(arm in ('full','manual','index'),'arm')
    header="""if(typeof tools.tool_search==="function")await tools.tool_search({query:"native_js js language python powershell bun code script_path",limit:1});
const call=async input=>{
 let r=await tools.mcp__native_js__js({title:"Проверить листы AUX",output_format:"raw",yield_after_ms:12000,...input});
 for(let j=0;j<10&&r.structuredContent?.state==="running";j++)r=await tools.mcp__native_js__js({job_id:r.structuredContent.job_id,title:"Дождаться ведомости",wait_ms:15000,output_format:"raw"});
 if(r.isError||r.structuredContent?.exit_code)throw Error(r.content?.[0]?.text||"Native returned an error");
 return r.structuredContent?.stdout?.text ? JSON.parse(r.structuredContent.stdout.text) : r.structuredContent;
};
"""
    if arm!='index':
        src=CODE.replace('FOLDER',repr(str(folder))).replace('REUSE',str(arm=='manual'))
        body='const result=await call({language:"python",code:'+pack(src)+'});text(result);'
    else:
        body='const shared='+pack(dict(storage=str(storage),name='panels'))+',project='+pack(str(folder))+""";
const v=await call({op:'index.update',inputs:{...shared,project,ocr:"off",tables:false}});
if(v.examined!==300||v.removed.length||v.issues.length)throw Error('wrong index');
const r=await call({op:'index.search',inputs:{...shared,query:'QF771'}});
if(r.next!=null||r.generation!==v.generation)throw Error('wrong read');
text({hits:r.matches.map(m=>[m.path,m.loc.page,m.hash]).sort(),parsed:v.updated.length});"""
    return 'store("scan",'+pack(header+body)+');await eval("(async()=>{"+load("scan")+"})()")'if initial else 'await eval("(async()=>{"+load("scan")+"})()")'
if __name__=='__main__':
    out=Path(sys.argv[1]).absolute()
    generate(out)
    print('300 PDF · 600 страниц · изменяются',', '.join(map(filename,DIFF)))
    for m in ['full','manual','index']:
        print(m,scripts(m,out/'documents',out,True))
    print('readback',set_inputs(out,0))
