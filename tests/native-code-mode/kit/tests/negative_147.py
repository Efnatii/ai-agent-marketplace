"""False records the verifier must reject. Only copies in memory are changed."""
from copy import deepcopy
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_147 as c
def run():
    if not __debug__:raise RuntimeError('Требуются включённые проверки')
    t=c.ROOT/'tests'
    e=c.ROOT/'evidence'
    def get(k):return c.load(e/(k+'-147.json'))
    rejected=[]
    def check(k,verify,cases):
        raw=get(k)
        verify(raw)
        for name,change in cases:
            x=deepcopy(raw)
            change(x)
            assert x!=raw and name not in rejected
            try:verify(x)
            except AssertionError:rejected.append(name)
            else:raise AssertionError('Не обнаружена подмена '+name)
    client=get('market')['marketplace']['cli']
    html=get('regression')['view']['native-raw-view.html']
    check('interop',lambda x:c.interoperability(x,t,client),[
        ('old-version',lambda x:x['before'].update(version='1.0.47')),
        ('switched-source',lambda x:x['after']['records'][0].update(source='a'*64)),
        ('hidden-retry',lambda x:x['after']['records'][5].update(calls=2)),
        ('false-ok',lambda x:x['after']['records'][5].update(exit=0)),
        ('empty',lambda x:x['after']['records'][0].update(out=c.sha_text(''))),
        ('esm',lambda x:x['after']['records'][-2].update(out='0'*64)),
        ('unstable',lambda x:x['before']['records'][-1].update(out='0'*64)),
    ])
    check('languages',lambda x:c.runtimes(x,t,client),[
        ('missing-runtime',lambda x:x['executed'].pop('julia')),
        ('wrong-tool',lambda x:x['executed']['rust'].update(route='node')),
        ('wrong-answer',lambda x:x['executed']['matlab'].update(output='')),
        ('unverified-process',lambda x:x['executed']['csharp'].update(program='')),
        ('hidden-failure',lambda x:x['executed']['octave'].update(exit=1)),
    ])
    check('node-pairs',lambda x:c.timing(x,t,client),[
        ('different-pins',lambda x:x.update(control=c.NEW)),
        ('missing-pair',lambda x:x['rows'].pop()),
        ('inflated-speed',lambda x:x['statistics']['compatibility'].update(improvement=99)),
        ('warm-source',lambda x:x['rows'][2]['B'].update(sources=['0'*64])),
        ('bad-answer',lambda x:x['rows'][1]['B'].update(answer=0)),
    ])
    def err(x):return x['after']['probes']['error']
    check('desktop',lambda x:c.desktop(x,html,client),[
        ('altered-source',lambda x:err(x).update(source='0'*64)),
        ('broken-render',lambda x:err(x).update(shown='0'*64)),
        ('broken-report',lambda x:err(x).update(report=False)),
        ('old-reason',lambda x:err(x).update(reason='Код завершения: 1.')),
        ('unseen-tab',lambda x:err(x).update(visible=0)),
        ('double',lambda x:err(x).update(visible=2)),
        ('unexpected-reload',lambda x:err(x).update(changes=3)),
        ('non-reproduction',lambda x:x['before']['probes']['error'].update(shownBytes=694)),
        ('height',lambda x:x['cases']['batch-align-again'].update(height=1)),
        ('missing-read',lambda x:x['cases']['timeout-view-wait'].update(contains=[])),
        ('mass-mount',lambda x:x['cases']['history-view-prior'].update(peak=23)),
        ('missing-recovery',lambda x:x['cases']['recovery-view-retry'].update(contains=[])),
        ('cache-underreported',lambda x:x['cases']['history-repeat-again'].update(loaded=1)),
    ])
    assert len(rejected)==30
    print('Отклонено подмен в проверочных данных',len(rejected))
if __name__=='__main__':run()
