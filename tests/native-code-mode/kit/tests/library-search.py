"""Exercise local search on Russian documents under both supported methods."""
import sys
sys.dont_write_bytecode=True
import json,os,time,tempfile,socket
from pathlib import Path
def main():
    assert __debug__
    attempts=[]
    def offline(*args,**kwargs):
        attempts.append(True)
        raise AssertionError('Unexpected network call')
    socket.socket.connect=socket.socket.connect_ex=socket.create_connection=socket.getaddrinfo=offline
    os.environ.update(HF_HUB_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    import native_documents as nd
    result={}
    with tempfile.TemporaryDirectory(dir=sys.argv[1],prefix='find-')as root:
        files=[]
        for i,body in enumerate(('Цена одного шкафа без НДС составляет 91700 рублей.', 'Утром городская библиотека закрыта на ремонт.', 'Кабель питания проложен в лотке у восточной стены.','Вкладка со сводными данными открывается по нажатию.')):
            f=Path(root)/(str(i)+'.txt')
            f.write_bytes(body.encode())
            files.append(f)
        for method,query in [('text','Цена шкафа'),('semantic','Сколько стоит электрический щит?')]:
            t=time.perf_counter()
            # Keep semantic test about an unambiguous cost question.
            idx=nd.Index(files,method=method)
            build=int((time.perf_counter()-t)*1000)
            t=time.perf_counter()
            hit=idx.search(query,limit=1)[0]
            run=int((time.perf_counter()-t)*1000)
            assert hit['file']=='0.txt'and '91700'in hit['text'],(method,hit)
            assert idx.last_refresh['embedded']==(4 if method=='semantic' else 0)
            fresh=idx.refresh()
            assert fresh=={'reparsed':[],'files':4,'parts':4,'embedded':0},fresh
            files[0].write_text('Цена одного шкафа без НДС составляет 114700 рублей.','utf8')
            try:idx.search(query)
            except RuntimeError:pass
            else:raise AssertionError('Stale source')
            change=idx.refresh()
            assert change['reparsed']==['0.txt'] and change['embedded']==(1 if method=='semantic' else 0)
            next_hit=idx.search(query,limit=1)[0]
            assert '114700'in next_hit['text'] and hit['sha256']!=next_hit['sha256']
            files[0].write_text('Цена одного шкафа без НДС составляет 91700 рублей.','utf8')
            result[method]=dict(first_build_ms=build,first_search_ms=run,from_file=hit['file'],score=hit['similarity'],refresh='one',cached='all',embedded_change=change['embedded'])
        assert not attempts
    result.update(network_attempts=len(attempts))
    print('NATIVE_EVIDENCE '+json.dumps(result,ensure_ascii=False,separators=(',',':')))
if __name__=='__main__':main()
