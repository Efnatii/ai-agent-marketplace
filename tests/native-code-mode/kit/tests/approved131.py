"""Use a supplied local manifest as the authority. Never derive permission from a tool suggestion."""
from pathlib import Path
import base64,hashlib
from harness132 import root,pack,digest,load,check
from libraries129 import sources,names,find
def install(a):
    stamp=sources(a)
    a.log.update(distributions=stamp,fetch=digest(Path(__file__).with_name('locked_sources129.mjs')),
        manager=digest(a.packs/'packages.mjs'),approvalTest=digest(__file__))
    versions={k:stamp[v]['version']for k,v in names.items()}
    staging=a.work/'Дистрибутивы'
    staging.mkdir()
    check(staging.resolve(strict=True)==staging and not any(staging.iterdir()),'Separate source folder')
    for item in stamp.values():
        f=item['filename']
        dest=staging/f
        with dest.open('xb')as fp:fp.write((root/'work/distribution129'/f).read_bytes())
        check(dest.resolve()==dest and digest(dest)==item['sha256'],'Staged input '+f)
    def validate():
        check({f.name:digest(f)for f in staging.iterdir() if f.is_file() and f.resolve()==f}=={v['filename']:v['sha256'] for v in stamp.values()},'Unexpected archive')
    tasks=load(root/'tests/first-actions-131.json')
    def label(lang):
        row,=[v for v in tasks if v['lang']==lang]
        return row['queries'][0]['inputs']['query']
    def pin(lang):
        key=names[lang]
        path=staging/stamp[key]['filename']
        sha='sha256:'+stamp[key]['sha256']
        if lang in ('node','bun'):sha='sha512-'+base64.b64encode(hashlib.sha512(path.read_bytes()).digest()).decode()
        return dict(name=key,version=versions[lang],language=lang,integrity=sha,archive=str(path))
    with a.open(write=True):
        validate()
        found,_=find(a,names)
        a.expect('no-matching-library-before-install',{k:None for k in names},found)
        engine,=(a.installed/'native-releases').iterdir()
        expected=(engine/'flow.sha256').read_text('ascii').strip()
        init="""const r=await tools.mcp__native_js__js({op:'kit',title:'Сверить библиотеку Code Mode',output_format:'raw'});
const k=r.structuredContent;
if(r.isError||k?.version!=="""+pack(a.log['version'])+"""||k?.sha256!=="""+pack(expected)+""") throw Error('kit');
store('verified-installer',k);text(JSON.stringify([k.version,k.sha256]));"""
        actual,_=a.execute('Получить проверенную библиотеку Code Mode',init)
        a.expect('matching-helper',[a.log['version'],expected],actual)
        start="""const kit=load('verified-installer'),flow=eval(kit.script)(tools,{catalog:()=>ALL_TOOLS,resources:kit.resources});"""
        # A real incorrect file must fail before the manager call.
        wrong={**pin('node'),'archive':pin('bun')['archive']}
        src=start+"const options="+pack(dict(language='node',approved=wrong))+"; const q="+pack(label('node'))+""";
const unapproved=await flow.ensure(q, {language:'node'});
let blocked=false;try{await flow.ensure(q,options)}catch(e){blocked=String(e).includes('Контрольная сумма')}
text(JSON.stringify([unapproved.choice.kind,unapproved.installed,blocked]));"""
        data,calls=a.execute('Убедиться, что неподходящий архив не запускается',src)
        a.expect('wrong-bytes-blocked',['install',False,True],data)
        a.expect('no-launch-for-mismatch',0,sum('script_path'in e['arguments']for e in calls))
        for lang,key in names.items():
            validate()
            approved=pin(lang)
            src=start+"const options="+pack(dict(language=lang,approved=approved))+"; const q="+pack(label(lang))+""";
try{
 const res=await flow.ensure(q,options);
 const again=await flow.ensure(q,options);
 text(JSON.stringify([res.choice.language,res.choice.name,res.choice.version,res.installed,again.installed]));
}catch(e){text(JSON.stringify({error:String(e).slice(0,350)}));}"""
            rows,calls=a.execute('Установить и повторно найти '+key+' в среде '+lang,src)
            a.expect('ready-'+lang,[lang,key,versions[lang],True,False],rows)
            paths=[e['arguments']for e in calls if 'script_path'in e['arguments']]
            a.expect('manager-runs-'+lang,1,len(paths))
            run,=paths
            check(Path(run['script_path'])==a.packs/'packages.mjs' and run['mode']=='isolated' and 'language'not in run
                  and run['args']==['add',lang,approved['archive']],'Bounded access to the package manager')
            a.expect('lock-cleared-'+lang,False,(a.packs/lang/'.install.lock').exists())
        validate()
        found,_=find(a,names)
        a.expect('same-session-catalog',versions,found)
    with a.open():
        found,_=find(a,names)
        a.expect('reconnected-catalog',versions,found)
        found,_=find(a,{'python':'et-xmlfile'})
        a.expect('transitive-xml-dependency',{'python':stamp['et-xmlfile']['version']},found)
