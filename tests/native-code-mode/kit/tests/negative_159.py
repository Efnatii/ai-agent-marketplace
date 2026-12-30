"""A proof should detect a broken observation even if its file hash is regenerated."""
import sys,copy
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_159 as c
def main():
    if not __debug__:raise RuntimeError('Run without -O')
    cases=[
        ('release-approval',c.process,[
            ('transaction.3.version','1.0.59'), ('transaction.1.registered',2),
            ('transaction.2.sourceHash',c.OLD), ('market.injection.rows',[]),
            ('market.marketplace.files',0), ('market.commands.commands',[]),
            ('market.routes.calls',35), ('market.marketplace.inventory',c.OLD),
            ('suites.launch-159.summary.fail',1), ('suites.contract.summary.pass',9),
            ('suites.args-158.summary.skipped',1), ('recovery.summary.fail',0)]),
        ('usage',c.usage,[
            ('sandbox','externalSandbox'), ('inference',True), ('directShell',True),
            ('inventory',c.OLD), ('engine','other'), ('versions.2',3), ('same',False),
            ('views.1.count',0), ('views.2.rows.0.1','one.txt'),
            ('views.2.rows.2.0',1), ('views.2.rows.2.1','one.txt'),
            ('values.2.2','9'), ('values.1.0','18'), ('tool','other'),
            ('expected','1259'), ('exact',True), ('sizes.0.0',320),
            ('sizes.1.1',120), ('sizes.1.2',''), ('unchanged',False)])
    ]
    count=0
    for name,fn,changes in cases:
        source=c.load(c.ROOT/'evidence'/(name+'-159.json'))
        fn(c.ROOT,source)
        for key,wrong in changes:
            cur=obj=copy.deepcopy(source)
            parts=[int(x) if x.isdigit() else x for x in key.split('.')]
            for p in parts[:-1]:cur=cur[p]
            assert type(cur[parts[-1]])!=type(wrong) or cur[parts[-1]]!=wrong
            cur[parts[-1]]=wrong
            try:fn(c.ROOT,obj)
            except AssertionError:count+=1
            else:raise RuntimeError((name,key))
    print(count,'incorrect observations rejected')
if __name__=='__main__':main()
