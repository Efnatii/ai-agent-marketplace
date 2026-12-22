"""Run the distributed cell in stock Code Mode. Produce the two input files locally, no inference."""
from pathlib import Path
import sys,tempfile,json,time
sys.dont_write_bytecode=True
from local_host import local_host,sha,pack
from roundtrip import result
base=Path(__file__).resolve().parents[1]
def main(cli,profile,label):
    assert __debug__ and label.isalnum()
    assert not (profile/'auth.json').exists()
    work=profile.parent/'Задания'
    assert work.is_dir() and profile.resolve()!=Path.home()/'.codex'
    out=base/'evidence'/('example-pages-'+label+'.json')
    out.parent.mkdir(exist_ok=True)
    (base/'work').mkdir(exist_ok=True)
    assert not out.exists()
    body=base/'examples/pages-in-code-mode.js'
    pragma,program=body.read_text('utf-8-sig').split('\n',1)
    assert pragma.startswith('// @exec:')
    alias='DOOR_SERVICE'
    report=dict(inventory=sha((base/'inventory.json').read_bytes()),test=sha(Path(__file__).read_bytes()),cli=sha(cli.read_bytes()),
             example=sha(body.read_bytes()),inference=False,checks=[],ok=False)
    assert report['inventory']==json.loads((profile/'code-mode/native-plugin/current.json').read_bytes())['sourceHash']
    def write():out.write_text(json.dumps(report,indent=2,ensure_ascii=False),'utf8')
    write()
    # Setting just mcp_servers.native_js.required creates a second, incomplete
    # transport for plugin-only profiles. Check the actual thread registration.
    with tempfile.TemporaryDirectory(dir=work,prefix='Тест ведомости ')as folder,local_host(cli,profile,work,base/'work'/('example-'+label+'.log'))as(host,_):
        thread=host.start();tid=thread['thread']['id']
        assert thread['sandbox']['type']=='readOnly' and thread['approvalPolicy']=='never'
        native,=[item for item in host.catalog(tid) if item['name']=='native_js']
        assert 'js' in native['tools']
        csv=Path(folder)/'демо.csv';aux=Path(folder)/'правило.md'
        for name,expected in [('полное',0),('пустое',None),('количество',7),('подмена','Изменился исходный файл'),
          ('отсутствие','Неполный набор'),('повтор','Неполный набор'),('обрыв','Число записей изменилось'),
          ('неверный тип','Количество должно быть'),('нет AUX','В правиле AUX нет'),('нет файла','Найти правило AUX')]:
            lines=[f'K{i};один;"текст; строка {i}";{i};X{i}'for i in range(100)]
            count='-'if name=='неверный тип'else ''if name=='пустое'else'7'if name=='количество'else'0'
            if name!='отсутствие':lines[-1]=f'{alias};один;"текст; 💡";{count};SQ-S'
            if name=='повтор':lines[2]=lines[-1]
            if name=='обрыв':lines.pop()
            csv.write_bytes(('ключ;вид;тема;количество;номер\n'+'\n'.join(lines)+'\n').encode('utf-8-sig'))
            rule='Эмпирическое правило проекта. допконтакт сохраняет `K1`, АВР блокирует `K2`'
            if name=='нет AUX':rule=rule.split(',')[0]
            aux.write_bytes((rule+'\n').encode('utf8'))
            source=dict(csv=str(csv),aux=str(aux if name!='нет файла'else aux.with_suffix('.missing')),csvDigest=sha(csv.read_bytes()),
                        auxDigest=sha(aux.read_bytes()),rows=100,key=alias)
            if name=='подмена':source['csvDigest']='0'*64
            stage=pragma+'\nstore("native.table.source",'+pack(source)+');\ntry {\n'+program+'\n} catch(e) {text(JSON.stringify({error:e.message}));}'
            obs,ops=host.turn(tid,[stage],name='Контроль ведомости · '+name)
            value=result(obs)
            calls=[v for v in ops if v['type']=='mcpToolCall']
            assert len(calls)==2 and all(v['server']=='native_js'and v['tool']=='js'for v in calls)
            q=dict(case=name,branches=len(calls),errors=sum(v['status']!='completed'or bool((v.get('result')or{}).get('isError'))for v in calls))
            if isinstance(expected,str):
                assert set(value)=={'error'} and expected in value['error'],(name,str(value)[:200])
                q.update(reason=expected,rejected=True)
            else:
                assert value['answer']==dict(key=alias,position='SQ-S',quantity=expected,page=2,aux_state='K1',aux_blocking='K2'),value
                segments=[('\r\n'.join(lines[i:i+10])+'\r\n').encode()for i in range(0,100,10)]+[(rule+'\r\n').encode()]
                flags=[dict(bytes=len(s),sha256=sha(s))for s in segments]
                assert value['receipts']==flags and q['errors']==0
                q.update(answer=value['answer'],confirmed=len(flags),trace=sha(flags))
            report['checks'].append(q);write()
    report['ok']=len(report['checks'])==10;write()
    print('Проверено',len(report['checks']),'сценариев. Пустое количество и ноль различаются. Отсутствие файла и подмена снимка распознаны.')
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
