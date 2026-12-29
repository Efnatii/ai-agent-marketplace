"""False records the verifier must reject. Only copies in memory are changed."""
from copy import deepcopy
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_146 as c
def run():
    if not __debug__:raise RuntimeError('Требуются включённые проверки')
    t=c.ROOT/'tests'
    e=c.ROOT/'evidence'
    def get(k):return c.load(e/(k+'-146.json'))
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
    def group(x):return x['policies']['workspace-write']
    def item(x,k):return group(x)[k]['values'][0]
    check('file-projects',lambda x:c.verify_files(t,x),[
        ('source',lambda x:item(x,'run-r')['script'].update(sha='0'*64)),
        ('wait',lambda x:item(x,'wait').update(waits=0)),
        ('last',lambda x:item(x,'wait')['finalScript'].update(sha='0'*64)),
        ('cargo',lambda x:item(x,'rust-local').update(out='v=231')),
        ('adapter',lambda x:item(x,'run-wasm').update(adapter='')),
        ('extra',lambda x:item(x,'run-lua').update(private=True)),
        ('args',lambda x:item(x,'lua-args').update(out='два')),
        ('no-output',lambda x:item(x,'empty-output').update(bytes=1)),
        ('report',lambda x:item(x,'display-report').update(codeShown=False)),
        ('view',lambda x:item(x,'display-raw_view').update(blocks=1)),
        ('edit',lambda x:group(x)['editing']['values'][1]['response'].update(out='42')),
        ('rejected',lambda x:item(x,'reject-0').update(readSource=True)),
        ('permissions',lambda x:x['policies']['read-only']['denied-write']['values'][0].update(absent=False)),
        ('error',lambda x:item(x,'failure-bad-sql').update(exit=0)),
    ])
    def agent(x):return x['after']['record']
    def first(x):return next(q for q in agent(x)['calls'] if q['executeFile'])
    def wait(x):return next(q for q in agent(x)['calls'] if q['isWait'])
    check('files-agent',c.verify_live,[
        ('path',lambda x:first(x).update(executeFile=False)),
        ('substitute',lambda x:first(x).update(lang='node')),
        ('second-run',lambda x:wait(x).update(executeFile=True)),
        ('last-output',lambda x:wait(x).update(result='неизвестно')),
        ('checksum',lambda x:wait(x)['scriptReceipt'].update(sha256='1'*64)),
        ('fallback',lambda x:agent(x).update(fallback=True)),
        ('model',lambda x:agent(x).update(model='other')),
        ('usage',lambda x:agent(x)['usage'].update(totalTokens=1)),
        ('file-boundary',lambda x:x['after']['fileDigests'].pop('loss.R')),
        ('same-task',lambda x:agent(x).update(prompt='0'*64)),
    ])
    check('revision',lambda x:c.verify_revision(t,x),[
        ('missing-R',lambda x:x['after']['rows'].pop(8)),
        ('owner',lambda x:x['after'].update(denied=359)),
        ('incomplete',lambda x:x['after']['rows'][4].update(job=0)),
        ('diff',lambda x:x['after']['rows'][6].update(replay=3)),
    ])
    check('file-choice',lambda x:c.verify_file_choice(t,x),[
        ('query',lambda x:x['after'][0].update(query='X')),
        ('paired',lambda x:x['after'][-1].update(direct=False)),
    ])
    check('routing',lambda x:c.verify_routing(t,x),[
        ('holdout',lambda x:x['retained'].pop()),
        ('replacement',lambda x:x['after']['rows'].__setitem__(1,x['after']['rows'][0])),
    ])
    check('csv',lambda x:c.verify_csv(t,x),[
        ('missing-run',lambda x:x['rows'].pop()),
        ('timer',lambda x:next(iter(x['rows'][0]['stats'].values())).update(ms=-1)),
        ('oracle',lambda x:x['mark']['oracle']['added'].clear()),
    ])
    market=c.load(e/'marketplace-stable146.json')
    check('desktop',lambda x:c.verify_desktop(x,market),[
        ('rerun',lambda x:x['validation'][1].update(runs=2)),
        ('failed-read',lambda x:x['validation'][1].update(read='failed')),
        ('wrong-tab',lambda x:x['turns']['prooferr'].update(active=['X'])),
        ('pinned-before',lambda x:x['pinnedBefore'].update(active=x['settled'])),
        ('manual',lambda x:x['selection'][1]['layouts'][3]['steps'][1].update(index=2)),
        ('duplicate',lambda x:x['selection'][1]['layouts'][2]['steps'][3].update(index=3)),
        ('renderer',lambda x:x['selection'][1]['layouts'][4]['steps'][2].update(jitter=12)),
        ('blank-status',lambda x:x['turns']['prooferr'].update(stderr=False)),
        ('lost-history',lambda x:x['controls']['batch-tab8-actual'].update(edited=False)),
        ('mass-mount',lambda x:x['controls']['history-view-base'].update(peak=36)),
        ('layout',lambda x:x['controls']['timeout-fold-payload'].update(height=1)),
        ('missing-branch',lambda x:x['turns']['mix'].update(branches=[])),
        ('syntax',lambda x:x['turns']['cable']['panels'][0].update(colors=1)),
    ])
    assert len(rejected)==48
    print('Отклонено подмен в проверочных данных',len(rejected))
if __name__=='__main__':run()
