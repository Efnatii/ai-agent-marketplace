"""Capture actual Native replies and the actual HTML resource, only from a disposable profile."""
from pathlib import Path
import json,sys,time,hashlib
sys.dont_write_bytecode=True
from live61 import Host,unique,receipt,accepted,raw_text

batch='native-execution/latest-batch'
resid='openai/widgetSessionId'
uri='ui://native-execution/v5/latest.html'
def collect(home):
    with Host(home) as c:
        w=c.chat()
        room=Path(home).resolve().parent/'review61'
        room.mkdir(exist_ok=True)
        events={}
        pending={}
        def observe(tab):
            group=tab['result']['_meta'][batch]
            tabs=group.get('deferredParts',{})
            snapshots={}
            for index,part in tabs.items():
                r=c.wait(c.request(w,dict(key=group['tabKey'],part=part),tool='native_view_wave',parent=tab['parent']))
                accepted(r)
                snapshots[str(part)]=r
            tab['stored']=snapshots
            return len(tabs)
        def submit(name,params,parent=None,scope=w,tool='js'):
            parent=parent or unique()
            call='exec-'+unique()
            key=c.request(scope,params,tool=tool,parent=parent,call_id=call)
            pending[name]=(key,dict(input=params,parent=parent,call=call),time.perf_counter())
        def finish(name,fail=False):
            key,item,start=pending.pop(name)
            reply=c.wait(key)
            item.update(result=reply,ms=round(1000*(time.perf_counter()-start),2))
            events[name]=item
            info=reply.get('_meta',{})
            groups=info.get(batch,{})
            if not name.startswith('kept-'):
                print(name,bool(info.get('ui',{}).get('resourceUri')),len(groups.get('titles',[])),len(groups.get('companions',[])),
                    str(groups.get('states',''))[:74],flush=True)
            if fail:assert reply.get('isError'),str(reply)[:200]
            else:accepted(reply)
            return item
        def sample(name,params,parent=None,scope=w,fail=False):
            submit(name,params,parent,scope)
            return finish(name,fail)
        def attached(event):
            return event['result'].get('_meta',{}).get('ui',{}).get('resourceUri')==uri
        def requested(name,title,code,lang='python',**params):
            return sample(name,dict(title=title,language=lang,code=code,**params))
        html=c.wait(c.send('resources/read',{'uri':uri,'_meta':w}))['contents'][0]['text']
        assert '<script' in html
        (room/'page.html').write_bytes(html.encode())
        props=c.tools['js']['inputSchema']['properties']
        assert props['action']['enum']==['cancel']
        first=sample('single',dict(title='Сверить точную сумму',language='python',code='from decimal import Decimal\nprint(Decimal("23.77")+Decimal("18.23"))'))
        assert attached(first)
        blank=requested('empty','Подготовить коэффициент','factor = 3')
        assert attached(blank)
        failure=unique()
        cause=dict(title='Проверить неизвестное обозначение',language='python',code='raise ValueError("Неизвестная марка К-61")')
        err=sample('failed',cause,failure,fail=True)
        assert not attached(err)
        assert err['result']['_meta'].get('native-execution/show-error') is True
        show=dict(title='Показать ошибку сверки',show_error=True)
        foreign=sample('other',show,failure,c.chat(),fail=True)
        assert 'К-61' not in str(foreign['result'])
        opened=sample('show',show,failure)
        assert attached(opened),str(opened['result'])[:300]
        again=sample('twice',show,failure)
        assert not attached(again)
        pair=unique()
        submit('bad',dict(title='Отклонить пустую строку',language='python',mode='isolated',code='raise ValueError("В строке 6 нет количества")'),pair)
        submit('good',dict(title='Сверить остатки по складам',language='python',mode='isolated',
            code='import time, json\ntime.sleep(0.7)\nprint(json.dumps({"total": 42, "rows": [17, 25]}))'),pair)
        bad=finish('bad',True)
        good=finish('good')
        assert attached(good) and not attached(bad)
        observe(good)
        assert not bad['result'].get('_meta',{}).get('native-execution/show-error')
        pic=requested('media','Проверить образец изображения',
            'await nodeRepl.emitImage({mimeType:"image/png",bytes:Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=","base64")})','node')
        assert any(x.get('type')=='image' for x in pic['result']['content'])
        wait=unique()
        started=sample('start',dict(title='Прочитать остатки',language='python',mode='isolated',output_format='raw',
            code='import time\ntime.sleep(.12)\nprint("А" * 17000 + " Сумма 42")',yield_after_ms=0),wait)
        job=accepted(started['result'])['job_id']
        done=sample('done',dict(title='Дождаться остатка',job_id=job,wait_total_ms=5000,output_format='raw'),wait)
        assert accepted(done['result'])['state']=='completed'
        tail=sample('tail',dict(title='Дочитать итог',job_id=job,stream='stdout',tail_bytes=100,preview=False,output_format='raw'))
        assert attached(tail)
        for n in range(32):
            last=requested('kept-'+str(n),'Проверить запись '+str(n+1),'nodeRepl.write(String('+str(n)+' + 1))','node')
        assert attached(last)
        restored=observe(last)
        assert 1<=restored<=12
        group=last['result']['_meta'][batch]
        foreign_read=c.wait(c.request(c.chat(),dict(key=group['tabKey'],part=next(iter(group['deferredParts'].values()))),
                            tool='native_view_wave',parent=last['parent']))
        assert foreign_read.get('isError')
        lost=unique()
        expired=sample('missing',dict(title='Дождаться утраченного запуска',job_id=unique(),wait_ms=0),lost,fail=True)
        final=sample('restore',show,lost)
        assert attached(final)
        records={k:t for k,t in events.items() if attached(t)}
        ids=set(t['result']['_meta'][resid] for t in records.values())
        assert len(ids)==1
        assert len(set(t['call'] for t in events.values()))==len(events)
        (room/'events.json').write_text(json.dumps(events,ensure_ascii=False),'utf8')
        receipt('cards-61',dict(events=len(events),host_replies=len(records),stable_session_ids=len(ids),old_events=32,
            deferred_restored=restored,other_session_refused=True,
            own_error_reopened=True,duplicate_reopen=False,foreign_refused=True,media=True,silent=True,
            wait=True,tail=True,resource_sha256=hashlib.sha256(html.encode()).hexdigest(),
            service_ms={k:v['ms'] for k,v in events.items() if not k.startswith('kept-')}))
if __name__=='__main__':collect(sys.argv[1])
