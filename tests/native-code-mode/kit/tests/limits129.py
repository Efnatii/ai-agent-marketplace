"""Reach the per-thread named session boundary in a disposable profile only."""
from pathlib import Path
import sys
from harness129 import Audit,digest
from libraries129 import details
from matrix129 import invoke

def run(label,tag):
    a=Audit(label,tag)
    a.log.update(test=digest(__file__),deps={f:digest(Path(__file__).with_name(f)) for f in ['libraries129.py','matrix129.py']})
    with a.open():
        def specs(n,create=True):
            token='slot'+str(n)
            label=('Сохранить' if create else 'Прочитать')+' номер '+str(n)+' в '
            rows=[('bun',('const slot:number='+str(n)+';' if create else '')+'console.log(slot)'),
                  ('python',('slot='+str(n)+'\n' if create else '')+'print(slot)'),
                  ('powershell',('$slot='+str(n)+';' if create else '')+'[Console]::WriteLine($slot)')]
            return [dict(details(k,src,label+k),session_id=token)for k,src in rows]
        for n in range(1,5):
            out=a.run('Открыть три независимые среды · '+str(n),specs(n))
            a.expect('created-'+str(n),[str(n)]*3,[r['value']for r in out])
        v=invoke(a,'Проверить отказ тринадцатого сеанса и сохранность остальных',r"""
        const blocked=await first({title:"Проверить границу именованных ядер",language:"bun",session_id:"overflow",code:"console.log(9090)"});
        const error=blocked.content?.[0]?.text??'';
        const once=await raw({title:"Получить разовый результат без нового сеанса",language:"bun",mode:"isolated",code:"console.log(9090)"});
        const d=await raw({op:"doctor",session_id:"slot1",title:"Уточнить среду через уже открытый сеанс"});
        emit([!!blocked.isError,!blocked.structuredContent?.job_id,/12 языковых сеансов/.test(error),/Код не выполнялся/.test(error),output(once),JSON.parse(output(d)).runs_code]);
        """,1)
        a.expect('blocked-no-execution-and-once',[True,True,True,True,'9090',False],v)
        for n in range(1,5):
            out=a.run('Перечитать состояние после отказа · '+str(n),specs(n,False))
            a.expect('kept-'+str(n),[str(n)]*3,[r['value']for r in out])
    a.finish()
if __name__=='__main__':run(*sys.argv[1:])
