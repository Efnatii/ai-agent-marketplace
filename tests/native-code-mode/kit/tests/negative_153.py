"""Check that contradictory evidence is rejected even if its outer hash was recomputed."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_153 as c
from copy import deepcopy
def change(row,k,v):
    assert row[k]!=v
    row[k]=v
def reject(name,run,mutate):
    original=c.load(c.ROOT/'evidence'/(name+'-153.json'))
    broken=deepcopy(original)
    mutate(broken)
    assert broken!=original
    try:run(broken)
    except AssertionError:return
    raise AssertionError('Accepted contradictory evidence: '+name)
def test():
    if not __debug__:raise RuntimeError('Run without -O')
    reject('choice',lambda v:c.choices(c.ROOT,v),lambda x:change(x['cases'][0]['after'],'actual','execute'))
    reject('choice',lambda v:c.choices(c.ROOT,v),lambda x:change(x['cases'][0]['after'],'forbidden',True))
    reject('choice',lambda v:c.choices(c.ROOT,v),lambda x:x['cases'].pop())
    reject('interactions',c.interactions,lambda x:change(x['steps'][6],'got',[]))
    reject('interactions',c.interactions,lambda x:change(x['scope'][1]['result'],'staleRefused',False))
    reject('market',c.market,lambda v:change(next(r for r in v['injection']['rows']if r['key']=='native-install')['body']['native-install'],'missing',[26]))
    reject('runtime',lambda v:c.runtime(c.ROOT,v),lambda x:change(x['packages']['reuse'],'added',['node']))
    reject('runtime',lambda v:c.runtime(c.ROOT,v),lambda x:change(x['limited']['210'],'headless',False))
    reject('runtime',lambda v:c.runtime(c.ROOT,v),lambda x:change(x['libraries']['228'],'observed',[0,0]))
    reject('runtime',lambda v:c.runtime(c.ROOT,v),lambda x:change(x['preflight']['edits']['rows'][0],'observed',[]))
    reject('display',lambda v:c.display(c.ROOT,v),lambda x:change(x['ui']['cases'][0]['checks'],'exactCopy',False))
    reject('regression',lambda v:c.regression(c.ROOT,v),lambda x:change(x['transaction'][3],'sourceHash',c.NEW))
    reject('speed',lambda v:c.timing(c.ROOT,v),lambda x:change(x['mixed']['statistics']['open'],'p90',[0,0]))
    reject('speed',lambda v:c.timing(c.ROOT,v),lambda x:change(x['mixed']['rows'][1],'order',[0,1]))
    d={n:c.load(c.ROOT/'evidence'/(n+'-153.json')) for n in c.PARTS}
    def confirm(q):c.qualification(c.ROOT,q,d)
    reject('qualification',confirm,lambda v:change(v['transaction'][3],'sourceHash',c.NEW))
    reject('qualification',confirm,lambda v:change(v['specialty']['after'][12],'got','tesserocr'))
    reject('qualification',confirm,lambda v:change(v['executed']['samples'][1],'observed',[0,[0,0]]))
    reject('qualification',confirm,lambda v:change(v['timing']['statistics']['projects'],'p90',[0,0]))
    print('18 altered records rejected')
if __name__=='__main__':test()
