"""False records the verifier must reject. Only copies in memory are changed."""
from copy import deepcopy
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_148 as c
def run():
    if not __debug__:raise RuntimeError('Требуются включённые проверки')
    t=c.ROOT/'tests'
    e=c.ROOT/'evidence'
    def get(k):return c.load(e/(k+'-148.json'))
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
    check('choice',lambda x:c.choices(x,t),[
        ('prior-success',lambda x:x['rows'][0]['before'].update({'pass':True})),
        ('different-batch',lambda x:x['rows'][2].update(batch='other')),
        ('duplicate',lambda x:x['rows'].__setitem__(28,x['rows'][27])),
        ('wrong-selection',lambda x:x['rows'][1].update(actual='rust',batch='rust')),
        ('wrong-scope',lambda x:x['reference'].update(current=c.V)),
        ('prior-install',lambda x:x['reference'].update(inventory=c.NEW)),
        ('claimed-model',lambda x:x.update(inference=True))])
    check('files',lambda x:c.files(x,client),[
        ('missing-language',lambda x:x['runs'].pop('cpp')),
        ('bad-csv',lambda x:x['runs']['sql'].update(out='2505')),
        ('type-forced',lambda x:x['runs']['rust'].update(languageArg='rust')),
        ('modified-script',lambda x:x['runs']['julia'].update(after='0'*64)),
        ('lost-ansi',lambda x:x['runs']['bun'].update(verbatim='120')),
        ('missing-alias',lambda x:x['runs']['matlab'].update(sourceAlias=False)),
        ('wrong-m',lambda x:x['runs']['octave'].update(languageArg='matlab')),
        ('direct-shell',lambda x:x['runs']['node'].update(noShell=False)),
        ('unconfirmed-tool',lambda x:x['doctor'].update(lua='missing'))])
    qs=c.choices(get('choice'),t)
    check('paired',lambda x:c.timing(x,t,client,qs),[
        ('missing-pair',lambda x:x['rows'].pop()),
        ('wrong-order',lambda x:x['rows'][2].update(order='XX')),
        ('lost-cost',lambda x:x['rows'][7]['B'].update(ms=0)),
        ('false-benefit',lambda x:x['statistics']['control'].update(threshold=True)),
        ('invented-ci',lambda x:x['statistics']['batch'].update(paired95=[1,99])),
        ('different-queries',lambda x:x['rows'][-1]['A'].update(queriesSha='0'*64))])
    check('terra',lambda x:c.terra(x,client),[
        ('model-replaced',lambda x:x['groups']['field'].update(model='other')),
        ('suppressed-error',lambda x:x['groups']['mixed'].update(mcpErrors=0)),
        ('file-vs-inline',lambda x:x.update(direct=15)),
        ('lost-runtime',lambda x:x['groups']['engine']['answers'].pop()),
        ('launcher-only',lambda x:x['groups']['field']['answers'][0].update(language='python')),
        ('wrong-value',lambda x:x['groups']['field']['answers'][1].update(output='gap=0',expected='gap=0')),
        ('fake-speed-tier',lambda x:x['prior'].update(tier='fast')),
        ('different-input',lambda x:x['prior'].update(prompt='1'*64)),
        ('underreported-cost',lambda x:x['groups']['field']['tokens'].update(totalTokens=1))])
    first=get('desktop')
    check('profiles',lambda x:c.profiles(x,client,first['additional']),[
        ('missing-restriction',lambda x:x['records'].pop()),
        ('ignored-registry',lambda x:next(v for v in x['records']if v['observed']['registry'])['observed'].update(registry=False)),
        ('unexpected-timeout',lambda x:x['records'][0]['observed'].update(timeout=True)),
        ('lost-preferences',lambda x:next(v for v in x['records']if v['case']=='original')['observed'].update(temp=False))])
    check('desktop',lambda x:c.desktop(x,html,client),[
        ('rewritten-timeout',lambda x:x['additional'].update(result='completed')),
        ('history-storm',lambda x:x['cases']['history-view-prior'].update(peak=36)),
        ('missing-trace',lambda x:x['cases']['batch-align-trace'].update(height=310)),
        ('changed-raw',lambda x:x['after']['probes']['error'].update(shownBytes=736)),
        ('history-imaginary-widget',lambda x:x['cases']['problem-err-panel'].update(visible=1))])
    check('reopen',lambda x:c.reopen(x,client,first),[
        ('second-script',lambda x:x.update(submitted=2)),
        ('different-job',lambda x:x.update(sameJob=False)),
        ('lost-syntax',lambda x:x['images']['probe-641-confirmed'].update(colors=1)),
        ('bad-value',lambda x:x['images']['probe-641-retained'].update(out='0')),
        ('resize',lambda x:x['images']['probe-641-retained'].update(height=0)),
        ('fake-image',lambda x:x['images']['probe-641-retained'].update(image='0'*64))])
    print('Rejected tampered evidence:',len(rejected))
if __name__=='__main__':run()
