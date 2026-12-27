"""The label is part of the call packet. Inspect it at start, finish and in persisted history."""
from pathlib import Path
import sys,hashlib
from harness129 import Audit,check,digest,pack
from matrix129 import JS
from libraries129 import details
def run(a):
    with a.open() as tid:
        enum=a.entry['inputSchema']['properties']['language']['enum']
        a.expect('documented-aliases',True,all(k in enum for k in ('node','js','javascript')))
        for i,k in enumerate(['node','javascript','js',None]):
            p=dict(title=['Сохранить число позиций','Прибавить две позиции','Проверить дополнение','Уточнить общее количество'][i],
                   code=('let label129=10;' if i==0 else 'label129+=2;')+'nodeRepl.write(String(label129))',session_id='one')
            if k:p.update(language=k)
            if i==1:p.update(source_type='javascript')
            row,=a.run('Проверить общую переменную Node.js',[p])
            a.expect('node-shared-'+str(i),str(10+2*i),row['value'])
        engine,=(a.installed/'native-releases').iterdir()
        verified=(engine/'flow.sha256').read_text('ascii').strip()
        responses,events=a.execute('Проверить подписи четырёх веток до отправки и после сохранения',
            JS+'const expected='+pack(verified)+';\n'+r"""
        const kit=await payload({title:'Прочитать модуль клиента Native',op:'kit'});
        if(kit.sha256!==expected||kit.version!=='1.0.29')throw Error('Release mismatch');
        const f=eval(kit.script)(tools,{catalog:()=>ALL_TOOLS});
        const list=await Promise.allSettled([
          f.native({language:'javascript',code:'nodeRepl.write("21")'}),
          f.native({title:'Native',language:'powershell',code:'[Console]::WriteLine(22)',yield_after_ms:15000}),
          f.native({title:'   ',language:'python',code:'print(23)',yield_after_ms:15000}),
          f.native({language:'bun',source_type:'typescript',code:'const n:number=24;console.log(n)',yield_after_ms:15000})]);
        emit(list.map(x=>x.status==='fulfilled'?output(x.value):String(x.reason)));
        """)
        a.expect('fallback-results',['21','22','23','24'],responses)
        actual={e['arguments'].get('language'):e['arguments']['title']for e in events if 'language' in e['arguments']}
        a.expect('four-action-titles',{'javascript':'Выполнить код в Node.js','powershell':'Выполнить код в PowerShell','python':'Выполнить код в Python','bun':'Выполнить TypeScript в Bun'},actual)
        batch=[details('python','print(31)','Сверить маркировку шкафа'),details('powershell','[Console]::WriteLine(32)','Найти файлы спецификации'),details('bun','console.log(33)','Проверить размеры корпуса')]
        a.expect('three-explicit-results',['31','32','33'],[r['value']for r in a.run('Сверить три параметра в одной ячейке',batch)])
        found=dict(a.traceitems)
    with a.open(resume=tid):
        rows=a.c.rpc('thread/read',dict(threadId=tid,includeTurns=True))['thread']
        old={i['id']:i['arguments'].get('title') for t in rows['turns']for i in t['items']if i['type']=='mcpToolCall'}
        a.expect('all-labels-after-resume',True,bool(found) and all(old.get(k)==v for k,v in found.items()))
        a.expect('no-extra-replayed-calls',len(found),len(old))
        row,=a.run('Прочитать результат после возобновления',[details('powershell','[Console]::WriteLine(2026)','Подтвердить версию комплекта')])
        a.expect('resumed-call','2026',row['value'])
if __name__=='__main__':
    a=Audit(*sys.argv[1:]);a.log.update(test=digest(__file__),dep=digest(Path(__file__).with_name('matrix129.py')))
    run(a);a.finish()
