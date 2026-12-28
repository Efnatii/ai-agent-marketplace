"""Install, use, update and remove one generated, offline CLI only in a disposable App Server profile."""
import sys,hashlib,json
from pathlib import Path
from harness136 import Audit,check,pack,digest,load,root
from new_packages130 import tar
from libraries129 import add,find
def archive(a,folder,name,cmd,n):
    ver=str(n)+'.0.0'
    package=folder/(name+'-'+ver+'.tgz')
    body=('#!/usr/bin/env node\n'
          'const [base,count]=process.argv.slice(2).map(Number);\n'
          'console.log(JSON.stringify([base-count,'+str(n)+']));\n')
    tar(package,{'package.json':pack(dict(name=name,version=ver,bin={cmd:'calc.mjs'},
        keywords=['connector','capacity','reserve'])), 'calc.mjs':body})
    a.log.setdefault('inputDigests',{})[ver]=digest(package)
    return package,ver,hashlib.sha256(body.encode()).hexdigest()
def locate(a,kind,expected):
    args=[dict(op='help',inputs=dict(query='Утилита для расчёта резерва разъёмов')),
          dict(catalog=dict(language='program',query='connector capacity reserve'))]
    src="""const input="""+pack(args)+""";
      const rows=await Promise.allSettled(input.map(async (x,i)=>{
        const r=await tools.mcp__native_js__js({...x,title:i?'Найти команду по ключевым словам':'Выбрать утилиту расчёта резерва',output_format:'raw'});
        if(r.isError||!r.structuredContent)throw Error('lookup');
        const v=i?r.structuredContent.items?.[0]:r.structuredContent.selection;
        return v?[v.language,v.name,v.package,v.version,v.interpreter,v.relative_path,v.signal]:null;
      }));text(JSON.stringify(rows.map(r=>r.status==='fulfilled'?r.value:'error')));"""
    found,_=a.execute('Проверить видимость утилиты · '+kind,src)
    a.expect(kind,[expected,expected],found)
    return found[0]
def main(label,tag):
    a=Audit(label,tag)
    a.log['test']=digest(__file__)
    folder=a.work/tag;folder.mkdir()
    check(folder.resolve()==folder and folder.is_relative_to(root/'work'),'test data')
    suffix=hashlib.sha256((label+'-'+tag).encode()).hexdigest()[:10]
    owner='ncm-tool-'+suffix
    cmd='probe-'+suffix
    store=(a.packs/'node')
    check(store.resolve()==store and store.is_relative_to(root/'work') and (store/'node_modules').resolve()==store/'node_modules','isolated npm')
    cfg=load(a.packs/'runtimes.json')
    node=Path(cfg['node']);npm=Path(cfg['npm'])
    check(node.is_absolute() and node.is_file() and npm.is_file() and npm.name=='npm-cli.js','runtime')
    target=store/'node_modules'/owner
    manifest=store/'package.json'
    check(not target.exists() and (not manifest.exists() or owner not in manifest.read_text('utf-8')),'unexpected existing package')
    with a.open(write=True):
        versions,manager=find(a,dict(node=owner))
        a.expect('empty',dict(node=None),versions)
        locate(a,'before',None)
        for n in (1,2):
            file,version,sha=archive(a,folder,owner,cmd,n)
            a.expect('install-'+version,0,add(a,manager,'node',file,'Добавить локальную утилиту '+version)['exit'])
            rel='node/node_modules/'+owner+'/calc.mjs'
            found=locate(a,'found-'+version,['program',cmd,owner,version,'node',rel,'metadata'])
            binary=a.packs/found[5]
            check(binary.resolve(strict=True)==target/'calc.mjs' and digest(binary)==sha,'unverified entrypoint')
            # No command text, npm shell shim or catalog-provided code is run.
            job,=a.run('Вызвать проверенную точку входа '+version,[dict(title='Вычислить резерв · '+version,
                    script_path=str(binary),args=['123','51'],mode='isolated',yield_after_ms=12000)])
            a.expect('result-'+version,[72,n],json.loads(job['value']))
        check(target.resolve()==target and target.parent==store/'node_modules' and digest(binary)==sha and
              load(target/'package.json')['name']==owner and owner in load(store/'package.json')['dependencies'],'owned fixture')
        args=['--prefix',str(store),'--cache',str(folder/'cache'),'--offline','--ignore-scripts','--no-audit','--no-fund','uninstall','--',owner]
        removal,=a.run('Исключить созданную утилиту из тестового каталога',[dict(title='Снять только одноразовый тестовый пакет',
                    mode='isolated',script_path=str(npm),args=args,timeout_ms=70000,yield_after_ms=13000)])
        a.expect('uninstall',[0,False],[removal['exit'],target.exists()])
        locate(a,'removed',None)
    with a.open():
        locate(a,'reopened',None)
    a.finish()
if __name__=='__main__':main(*sys.argv[1:])
