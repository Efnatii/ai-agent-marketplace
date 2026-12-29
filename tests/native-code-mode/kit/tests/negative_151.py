"""Verify that common regressions are actually rejected, without touching packaged files."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_151 as chk
def reject(key,fn,mutate):
    data=chk.load(chk.ROOT/'evidence'/(key+'-151.json'))
    fn(data)
    mutate(data)
    try:fn(data)
    except (ValueError,AssertionError):return
    raise AssertionError(key)
def main():
    reject('paired',chk.samples,lambda x:x['rows'][1].update(number=1))
    reject('paired',chk.samples,lambda x:x['summary']['B'].update(median=0))
    reject('choices',chk.choices,lambda x:x['cases']['tables']['B']['calls'][0].update(audit=False))
    reject('choices',chk.choices,lambda x:x['cases']['project']['B']['calls'][1].update(lang='node'))
    reject('choices',chk.choices,lambda x:x['cases']['project']['B'].update(prompt='0'*64))
    reject('market',chk.market,lambda x:next(r for r in x['injection']['rows']if r['key']=='native-find')['body']['native-find'].update(matched=14,complete_body=False))
    reject('market',chk.market,lambda x:x['marketplace'].update(inventory='0'*64))
    reject('desktop',chk.desktop,lambda x:x['records']['history-view-initial'].update(peak=36))
    reject('desktop',chk.desktop,lambda x:x['records']['history-repeat-return'].update(firstSeen=36))
    reject('regression',lambda d:chk.regression(chk.ROOT,d),lambda x:x['transaction'][3].update(sourceHash=chk.NEW))
    print('10 mutations rejected')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O')
    main()
