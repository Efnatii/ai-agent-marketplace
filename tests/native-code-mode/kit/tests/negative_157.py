"""A proof should detect a broken observation even if its file hash is regenerated."""
import sys,copy
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_157 as c
def main():
    if not __debug__:raise RuntimeError('Run without -O')
    cases=[
        ('release-approval',c.process,[
            ('transaction.3.version','1.0.57'), ('transaction.1.registered',2),
            ('market.injection.rows',[]),('market.marketplace.files',0),
            ('suites.revision-flow-157.summary.fail',1)]),
        ('application',c.application,[
            ('actions.2.keys',['edit','code','inputs']),('actions.3.action','inline'),
            ('actions.4.status','completed'),('staleRejected',False),('sameRevision',False),
            ('recovered',False),('executed.2','42'),('docs.0','line'),('inference',True)]),
        ('browser',c.browser,[
            ('result.launch','session'),('calls.3.keys',['code']),('result.sizes.1.2','41'),('fixture',False)]),
        ('review',c.review,[
            ('rows.0.type',2),('rows.0.found',[]),('rows.1.control',['SRC02']),('rows.0.good','a'*64),
            ('checks.0.ok',False),('rows.0.detected',False),('rows.0.id','SRC02')]),
        ('selection',c.selection,[
            ('issued.single.rows.0.actual','edit'),('issued.batch.rows.0.ok',False),
            ('baseline.batch.rows.0.actual','wrong'),('field.after.5.1','wrong'),
            ('issued.batch.tag',c.prior.OLD)]),
        ('timing',c.timing,[
            ('rows.1.order','AB'),('rows.2.A.ms',-1),('rows.1.B.version','old'),('rows.1.number',1)])
    ]
    count=0
    for name,fn,changes in cases:
        source=c.load(c.ROOT/'evidence'/(name+'-157.json'))
        fn(c.ROOT,source)
        for key,wrong in changes:
            cur=obj=copy.deepcopy(source)
            parts=[int(x) if x.isdigit() else x for x in key.split('.')]
            for p in parts[:-1]:cur=cur[p]
            assert cur[parts[-1]]!=wrong
            cur[parts[-1]]=wrong
            try:fn(c.ROOT,obj)
            except AssertionError:count+=1
            else:raise RuntimeError((name,key))
    print(count,'incorrect observations rejected')
if __name__=='__main__':main()
