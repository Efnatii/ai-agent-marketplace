"""Install a local Bun build plugin in the test home. Compile via the host API with and without it."""
from pathlib import Path
import gzip,io,sys,tarfile,hashlib
from harness129 import Audit,check,make,digest,pack,load
from libraries129 import details,find,add
plugin=r"""import {fileURLToPath} from 'node:url';
export const origin=fileURLToPath(import.meta.url);
export function parts(factor){
  let loads=0;
  return {count:()=>loads,plugin:{name:'panel-list',setup(build){
    build.onResolve({filter:/^native-bom:/},({path})=>({path:path.slice(11),namespace:'panel-list'}));
    build.onLoad({filter:/.*/,namespace:'panel-list'},({path})=>{
      const ns=path.split('+').map(Number);
      if(!ns.length || ns.some(n=>!Number.isSafeInteger(n)||n<0))throw Error('BAD_BOM');
      loads+=1;
      const total=ns.reduce((s,n)=>s+n,0)*factor;
      return {contents:'export default "COUNT_FROM_EXTENSION_'+total+'";',loader:'js'};
    });
  }}};
}
"""
def make_mod(a,name):
    manifest=dict(name=name,type='module',version='1.0.0',main='index.mjs')
    tar=io.BytesIO()
    with tarfile.open(fileobj=tar,mode='w',format=tarfile.USTAR_FORMAT)as f:
        for n,b in [('package.json',pack(manifest).encode()),('index.mjs',plugin.encode())]:
            t=tarfile.TarInfo('package/'+n)
            t.size=len(b)
            f.addfile(t,io.BytesIO(b))
    file=a.work/(name+'.tgz')
    with file.open('xb') as fd:fd.write(gzip.compress(tar.getvalue(),mtime=0))
    return file
def exercise(label,tag):
    a=Audit(label,tag)
    name='native-parts-'+hashlib.sha256(tag.encode()).hexdigest()[:10]
    file=make_mod(a,name)
    a.log.update(test=digest(__file__),dep=digest(Path(__file__).with_name('libraries129.py')),extension=name,distribution=digest(file))
    installed=a.packs/'bun/node_modules'/name
    check(not installed.exists(),'A fresh name is required')
    sample=a.work/(name+'.ts')
    with sample.open('x',encoding='utf-8',newline='\n')as fp:fp.write('export {default} from "native-bom:3+8";\n')
    a.log['sample']=digest(sample)
    def ts(title,source):
        row,=a.run(title,[details('bun',source,title)])
        return row['value']
    plan='const bundle=async (plugins:any[])=>await Bun.build({entrypoints:['+pack(str(sample))+'],target:"bun",throw:false,plugins});'
    off='console.log(String((await bundle([])).success))'
    before=a.packs/'bun/node_modules/decimal.js/package.json'
    dep=digest(before)
    with a.open(write=True):
        found,manager=find(a,{'bun':name})
        a.expect('module-not-installed',{'bun':None},found)
        a.expect('without-plugin','false',ts('Проверить сборку без обработчика спецификации',plan+off))
        install=add(a,manager,'bun',file,'Установить локальный плагин спецификации для Bun')
        a.expect('install-bun-plugin',0,install['exit'])
        a.expect('preserve-existing-library',dep,digest(before))
        a.expect('catalog-bun-plugin',{'bun':'1.0.0'},find(a,{'bun':name})[0])
    entry=installed/'index.mjs'
    check(entry.resolve()==entry and digest(entry)==hashlib.sha256(plugin.encode()).hexdigest(),'Installed source')
    a.log['module']=digest(entry)
    for n,factor in enumerate([1,3]):
        with a.open(write=True):
            path=ts('Подключить плагин через загрузчик Bun',plan+'const {parts,origin}=await import("'+name+'"); console.log(origin)')
            a.expect('actual-path-'+str(n),True,Path(path).resolve()==entry)
            value=ts('Собрать ведомость через Bun.build',r'''
const handler=parts('''+str(factor)+r''');
const result=await bundle([handler.plugin]);
const body=result.success?await result.outputs[0].text():"";
const match=body.match(/COUNT_FROM_EXTENSION_([0-9]+)/);
console.log([result.success,handler.count(),match?.[1]??"-"].join("/"))
''')
            a.expect('compiled-'+str(n),'true/1/'+str(11*factor),value)
            a.expect('disable-'+str(n),'false',ts('Отключить расширение для следующей сборки',off))
            a.expect('existing-library-'+str(n),'70.40',ts('Посчитать стоимость прежней библиотекой decimal.js',
                'const {Decimal}=await import("decimal.js"); console.log(new Decimal("12.40").times(3).plus(new Decimal("4.15").times(8)).toFixed(2))'))
    a.finish()
if __name__=='__main__':exercise(*sys.argv[1:])
