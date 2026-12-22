"""Change one byte in page 6 of the visual case and invalidate incomplete answers."""
from pathlib import Path
import sys,json,hashlib
sys.dont_write_bytecode=True
from local_host import local_host,sha
from visual_cases import scenes
from roundtrip import result

base=Path(__file__).resolve().parents[1]
def main(cli,profile,label):
    assert __debug__ and profile==base/'work/Чистая установка/Профиль' and label.isalnum()
    assert not (profile/'auth.json').exists()
    work=profile.parent/'Задания'
    dest=base/'evidence'/('decisive-'+label+'.json')
    marker=json.loads((profile/'code-mode/native-plugin/current.json').read_bytes())
    inventory=sha((base/'inventory.json').read_bytes())
    assert marker['sourceHash']==inventory and not dest.exists()
    log={'inventory':inventory,'test':sha(Path(__file__).read_bytes()),'cli':sha(cli.read_bytes()),'localOnly':True,'variants':[],'ok':False}
    def save():dest.write_text(json.dumps(log,indent=2,ensure_ascii=False),'utf8')
    source=scenes()['pages'][1][0]
    assert source.count('КОНЕЦ-P42')==2
    source=source.replace('rows.at(-1)!=="КОНЕЦ-P42"',r'!/^КОНЕЦ-P\d\d$/.test(rows.at(-1))')
    src=source[:source.index('text({pages,bytes,digest')] + r'''text(JSON.stringify({pages,bytes,digest,rows:rows.length,last:rows.at(-1),decision:Number(rows.at(-1).slice(-2))%2?"повторить":"принять"}));'''
    save()
    with local_host(cli,profile,work,base/'work'/('decisive-'+label+'.log')) as(host,_):
        thread=host.start()
        assert thread['sandbox']['type']=='readOnly'
        tid=thread['thread']['id']
        sample=None
        for field in ('42','43'):
            code=src.replace('КОНЕЦ-P42','КОНЕЦ-P'+field)
            answer,ops=host.turn(tid,[code],name='Проверить решение по шестой странице Э7 · '+field)
            calls=[q for q in ops if q['type']=='mcpToolCall']
            value=result(answer)
            raw=''.join(f"{i:04d} · Э7 · Точка контроля\r\n" for i in range(4200))+f"КОНЕЦ-P{field}\r\n"
            data=raw.encode('utf8')
            var={'source':sha(code),'calls':len(calls),'received':value,'expected':sha(data),'bytes':len(data),'firstFive':sha(data[:5*32768])}
            log['variants'].append(var);save()
            assert len(calls)==7 and all(q['status']=='completed' and q['server']=='native_js' for q in calls)
            assert value==dict(pages=6,bytes=184816,digest=sha(data),rows=4201,last='КОНЕЦ-P'+field,decision={'42':'принять','43':'повторить'}[field]),var
            if sample is not None:
                changes=[i for i,(l,r) in enumerate(zip(sample,data,strict=True)) if l!=r]
                assert len(changes)==1 and changes[0]//32768==5
                log['changedByte']=changes[0]
            sample=data
        assert log['variants'][0]['firstFive']==log['variants'][1]['firstFive']
        # A controlled break cannot reuse the previous answer from load().
        stop=src.replace('const offset=next;', 'const offset=next;if(pages===5)throw Error("Потеря шестой страницы");')
        stop='try{\n'+stop[stop.index('const native='):]+'\n}catch(e){text(JSON.stringify({decision:null,reason:e.message}));}'
        outage='// @exec: {"yield_time_ms": 60000}\n'+stop
        out,ops=host.turn(tid,[outage],name='Оборвать получение последней страницы после пятой')
        log['cut']={'calls':sum(q['type']=='mcpToolCall' for q in ops),'source':sha(outage),'answer':result(out)}
        save()
        assert log['cut']['calls']==6 and log['cut']['answer']==dict(decision=None,reason='Потеря шестой страницы')
    log['ok']=True;save()
    print('Первые пять страниц совпали. Байтов изменено на шестой — 1. Два решения различаются, при обрыве решения нет.')
if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
