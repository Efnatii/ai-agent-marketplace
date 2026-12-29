"""Verify that common regressions are actually rejected, without touching packaged files."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_152 as chk
def reject(key,fn,mutate):
    data=chk.load(chk.ROOT/'evidence'/(key+'-152.json'))
    fn(data)
    mutate(data)
    try:fn(data)
    except (ValueError,AssertionError):return
    raise AssertionError(key)
def main():
    route=lambda d:chk.routing(chk.ROOT,d)
    tests=lambda d:chk.regression(chk.ROOT,d)
    reject('routing',route,lambda x:x['runs'][1]['rows'][0].update(seen='diff'))
    reject('routing',route,lambda x:x['runs'][1]['rows'][1].update(grouped='check'))
    reject('routing',route,lambda x:x['runs'][1]['rows'][1].update(want='query'))
    reject('routing',route,lambda x:x['runs'][0].update(passed=26))
    reject('routing',route,lambda x:x['runs'][0]['rows'].pop())
    reject('routing',route,lambda x:x['runs'][1]['rows'][3].update(same=False))
    reject('regression',tests,lambda x:x['transaction'][3].update(sourceHash=chk.NEW))
    reject('regression',tests,lambda x:x['suites']['compare-152']['result'].update(skipped=1))
    reject('regression',tests,lambda x:x['view'].popitem())
    reject('market',chk.market,lambda x:x['injection']['rows'][1].update(received=['unknown']))
    reject('market',chk.market,lambda x:next(p['status']for p in x['routes']['probes']if p['status']).__setitem__(0,'failed'))
    reject('market',chk.market,lambda x:x['marketplace'].update(unchanged=False))
    print('12 mutations rejected')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O')
    main()
