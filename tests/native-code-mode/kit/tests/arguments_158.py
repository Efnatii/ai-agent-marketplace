"""Observe the actual MCP transport before replaying its widget payloads.
Use a pre-provisioned isolated Native agent home, never the production profile.
"""
from pathlib import Path
import hashlib, json, sys, uuid
sys.dont_write_bytecode=True
from session_client import Client, BASE, digest, pack
key='native-execution/arguments'
revision='native-execution/revision'

def check(home, out, plugin):
    assert __debug__ and home.resolve()==home and not (home/'auth.json').exists()
    assert out.resolve()==out and not out.exists()
    out.mkdir()
    workspace=out/'data'
    workspace.mkdir()
    files={'сводка 1.txt':'12','таблица 2.txt':'25','план.csv':'36','итог.csv':'9','смета.txt':'14'}
    for name,value in files.items():
        (workspace/name).write_text(value,encoding='utf8')
    prefix='argv'+uuid.uuid4().hex[:10]
    a=['сводка 1.txt','таблица 2.txt']
    b=['план.csv','итог.csv','смета.txt']
    code="""import fs from 'node:fs/promises';
const rows = await Promise.all(process.argv.slice(1).map(f => fs.readFile(f, 'utf8')));
console.log(rows.length);"""
    total='console.log(rows.reduce((sum, value) => sum + Number(value), 0));'
    names=[]
    log=[]
    with Client(home,workspace,plugin/'agent.mjs') as client:
        def run(name,values,want=None,failed=False,connection=client,**options):
            r=connection.call(**options)
            m=r.get('_meta',{})
            assert bool(r.get('isError'))==failed,(name,str(r.get('content'))[:200])
            info=m.get(key)
            if values is None:assert info is None,name
            else:
                assert info and info['rows']==values,(name,info)
                assert info['count']==len(values)
            s=r.get('structuredContent',{})
            assert key not in pack(s) and key not in pack(r.get('content'))
            stdout=s.get('stdout',{}).get('text','').strip()
            if want is not None:assert stdout==want,(name,stdout[:80])
            data=dict(name=name,ref=m.get(revision,{}).get('ref'),version=m.get(revision,{}).get('version'),
                roles=list(options),error=failed,arguments=len(values or []),stdout=stdout,sha=digest_json(r))
            log.append(data)
            # The public demonstration excludes session capabilities, launch paths and job handles.
            # Keep exactly the display fields needed for the selected case.
            clean={k:v for k,v in m.items() if k in (key,revision,'native-execution/raw','native-execution/title',
                'native-execution/report','native-execution/file-command','native-execution/output','native-execution/job-output')}
            if revision in clean:clean[revision]={k:v for k,v in clean[revision].items() if k!='key'}
            public=dict(content=[x for x in r['content'] if x['type']=='text'],_meta=clean)
            if failed:public['isError']=True
            if s:public['structuredContent']={k:s[k]for k in ['stdout','stderr','exit_code','state','signal']if k in s}
            inp={k:v for k,v in options.items() if k in ('code','language','output_format','title','source_type')}
            (out/(name+'.json')).write_text(pack(dict(result=public,input=inp)),encoding='utf8')
            names.append(name)
            print(name,len(values or []),stdout[:28],flush=True)
            return r
        def numbered(items):return [[i+1,v]for i,v in enumerate(items)]
        def submit(name,request,argv,expect,title):
            return run(name,numbered(argv),expect,title=title,output_format='raw',yield_after_ms=15000,args=argv,**request)
        r=submit('initial',dict(language='node',mode='isolated',code_ref=prefix,code=code),a,'2','Сосчитать файлы')
        v1=r['structuredContent']['source_revision']
        assert v1['ref']==prefix and v1['version']==1
        r=submit('edit',dict(edit={'ref':v1['ref'],'changes':[dict(start=3,end=3,expected='console.log(rows.length);',text=total)]}),a,'37','Сверить сводку и таблицу')
        v2=r['structuredContent']['source_revision']
        assert v2['version']==2 and v1['ref']!=v2['ref']
        repeat=dict(edit={'ref':v2['ref'],'action':'rerun'})
        r=submit('rerun',repeat,b,'59','Сверить план, итог и смету')
        assert r['structuredContent']['source_revision']==v2
        r=submit('repeat',repeat,[a[1],a[1]],'50','Проверить две партии')
        assert r['structuredContent']['source_revision']==v2
        r=run('named',[['page','4'],['batch','массив · 3'],['apiToken','•••']], '7',
            code='print(native_values["page"] + len(native_values["batch"]))',language='python',title='Сверить входы Python',
            inputs=dict(page=4,batch=[1,2,3],apiToken='fictional-canary'),output_format='raw',yield_after_ms=15000)
        assert 'fictional-canary' not in pack(r)
        run('empty',None,'17',title='Проверить запуск без аргументов',
            code='console.log(17)',language='node',mode='isolated',output_format='raw',yield_after_ms=15000)
        argv=[f'Отдел {i:02d}/перечень материалов.csv' for i in range(1,23)]
        run('large',numbered(argv),'22',title='Проверить длинный перечень файлов',
            code='console.log(process.argv.slice(1).length)',language='node',mode='isolated',
            args=argv,output_format='raw',yield_after_ms=15000)
        run('failed',[[1,'нет файла.csv']],failed=True,title='Проверить ошибку чтения',
            args=['нет файла.csv'],output_format='raw',yield_after_ms=15000,**repeat)
        v=['Секция 12','--token','•••']
        r=run('background',numbered(v),title='Запустить в фоне',
            code='await new Promise(r=>setTimeout(r,400)); console.log(process.argv.slice(1).length)',
            language='node',mode='isolated',args=['Секция 12','--token','fictional-canary'],output_format='raw',yield_after_ms=0)
        assert r['structuredContent']['state']=='running'
        end=run('wait',numbered(v),'3',title='Дождаться завершения',job_id=r['structuredContent']['job_id'],
            wait_ms=15000,output_format='raw')
        assert 'fictional-canary' not in pack(end.get('_meta'))
        run('report',[[1,'Секция 1'],[2,'Секция 2']],title='Сверить отчёт',code='console.log(process.argv.slice(1).length)',
            args=['Секция 1','Секция 2'],language='node',mode='isolated',output_format='report',yield_after_ms=15000)
        run('literal',[[1,'данные.csv']],title='Проверить исходный вывод',code='console.log(process.argv.slice(1).length)',
            args=['данные.csv'],language='node',mode='isolated',output_format='raw_view',yield_after_ms=15000)
    with Client(home,Path(__file__).resolve().parent,plugin/'agent.mjs') as file_client:
        run('file',[[1,'--mode'],[2,'две строки'],[3,'--token'],[4,'•••']],connection=file_client,
            title='Проверить запуск готового файла',script_path=str(Path(__file__).resolve()),
            args=['--mode','две строки','--token','fictional-canary'],language='python',
            mode='isolated',output_format='report',yield_after_ms=15000)
        assert 'fictional-canary' not in (out/'file.json').read_text('utf8')
        assert 'fictional-canary' not in (out/'wait.json').read_text('utf8')
        proof=dict(engine=next((plugin/'native-releases').iterdir()).name,client=client.server.get('version'),
            driver=digest(__file__),calls=log,sameRevision=True,automatic=False)
        (out/'proof.json').write_text(pack(proof),encoding='utf8')
        print('Checked',len(log),'calls.')
def digest_json(r):return hashlib.sha256(pack(r).encode()).hexdigest()
if __name__=='__main__':
    if sys.argv[1:2]==['--mode']:print(len(sys.argv)-1)
    else:check(Path(sys.argv[1]).absolute(),Path(sys.argv[2]).absolute(),Path(sys.argv[3]).absolute())
