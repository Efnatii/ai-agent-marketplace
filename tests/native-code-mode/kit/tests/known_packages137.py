"""Offline installation of four locked public packages. Distinguish registry matches from real usage."""
import sys
from harness137 import Audit,digest,pack,make
from libraries129 import names,exercise,sources
from approved131 import install
def main(label,tag,phase='all'):
    a=Audit(label,tag)
    a.log.update(test=digest(__file__),packageTests=digest(__file__.replace('known_packages137.py','libraries129.py')),phase=phase)
    if phase=='all':
        install(a)
    if phase in ('all','use'):
        exercise(a)
    versions=sources(a)
    with a.open(desktop=True):
        tasks=['Получить поля CSV с заголовками и переносами в кавычках в Node.js',
               'Проверить в TypeScript округление сумм до копеек',
               'Прочитать формулы и стили в файле XLSX',
               'Показать листы Excel через PowerShell']
        src="""const queries="""+pack(tasks)+""";
        const picks=await Promise.allSettled(queries.map(async query=>{
          const r=await tools.mcp__native_js__js({title:'Выбрать средство · '+query.slice(0,55),op:'help',inputs:{query},output_format:'raw'});
          if(r.isError)throw Error('help');
          const x=r.structuredContent.selection;
          return [x.language,x.name,x.version];
        }));
        text(JSON.stringify(picks.map(x=>x.status==='fulfilled'?x.value:'failed')));"""
        rows,_=a.execute('Выбрать специализированный пакет без указания его имени',src)
        a.expect('matched-locked-packages',[[lng,pkg,versions[pkg]['version']]for lng,pkg in names.items()],rows)
    a.finish()
if __name__=='__main__':main(*sys.argv[1:])
