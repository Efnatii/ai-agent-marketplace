"""These are real Codex App Server turns. The loopback fixture supplies the Code Mode source."""
from harness132 import Audit,pack,check,make,digest,load,root
from pathlib import Path
import sys,re
def run(label,tag):
    a=Audit(label,tag)
    a.log['test']=digest(__file__)
    with a.open(desktop=True):
        native=dict(name='mcp__native_js__js',description=a.entry['description'],parameters=a.entry['inputSchema'])
        out=a.attempt/'schema.json'
        make(out,native)
        a.log['schema']=digest(out)
        a.expect('explicit-auto',True,'auto' in native['parameters']['properties']['language']['enum'])
        snippets=[
          ('Сложить значения в Node.js','nodeRepl.write(String(39+3))'),
          ('Сумма по массиву Python','from math import fsum\nprint(int(fsum([37,5])))'),
          ('Сложить целые в PowerShell','[Console]::WriteLine(21+21)'),
          ('Рассчитать сумму в TypeScript','const total: number=6*7;console.log(total);')]
        rows=a.run('Определить среду по первой инструкции',[dict(title=title,code=src,language='auto')for title,src in snippets])
        a.expect('auto-inline',['42']*4,[x['value']for x in rows])
        distinct=[dict(title='Автовыбор · '+name,code=src.replace('total','costValue'))for name,src in snippets]
        rows=a.run('Распознать среды без указания языка',distinct)
        a.expect('implicit',['42']*4,[x['value']for x in rows])
        direct,=a.run('Отдельно направить TypeScript в Bun',[dict(language='typescript',title='Обработать точную дробь в Bun',code='const share:number=0.125;console.log(share*336)')])
        a.expect('ts-alias','42',direct['value'])
        foo,=a.run('Сохранить штатный JavaScript при пропуске среды',[dict(title='Проверить вложенный текст',code='nodeRepl.write(String("import os".length+33))')])
        a.expect('no-implicit-string-exec','42',foo['value'])
        bad,=a.run('Исключить запуск неоднозначного исходника',[dict(title='Проверить границу распознавания',language='auto',code='value = 6 * 7')],(0,))
        a.expect('ambiguous-refused',True,'язык явно'in bad['value'])
        kits,=list((a.installed/'native-releases').iterdir())
        expect=(kits/'flow.sha256').read_text('ascii').strip()
        src="""const kit=await tools.mcp__native_js__js({op:'kit',title:'Получить Code Mode',output_format:'raw'});
        const m=kit.structuredContent;
        if(kit.isError||m?.sha256!=="""+pack(expect)+"""||m?.version!=="""+pack(a.log['version'])+""")throw Error('kit');
        const f=eval(m.script)(tools,{catalog:()=>ALL_TOOLS,resources:m.resources});
        const result=await f.auto("Определить SHA256 файла",{
          node:{code:"nodeRepl.write((await import('node:crypto')).createHash('sha256').update('abc').digest('hex'))"},
          python:{code:"raise RuntimeError()"}
        },{title:'Вычислить проверочную сумму'});
        text(JSON.stringify([result.choice.key,result.reply.content[0].text]));"""
        value,calls=a.execute('Выбрать и выполнить единственную ветку',src)
        a.expect('actual-dispatch',['node','ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'],value)
        a.expect('no-wrapper',3,len(calls))
    a.finish()
if __name__=='__main__': run(*sys.argv[1:])
