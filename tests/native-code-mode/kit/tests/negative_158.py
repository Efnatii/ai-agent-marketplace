"""A proof should detect a broken observation even if its file hash is regenerated."""
import sys,copy
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_158 as c
def main():
    if not __debug__:raise RuntimeError('Run without -O')
    cases=[
        ('release-approval',c.process,[
            ('transaction.3.version','1.0.58'), ('transaction.1.registered',2),
            ('market.injection.rows',[]),('market.marketplace.files',0),
            ('suites.revision-flow-157.summary.fail',1),('control.review-158.summary.fail',0),('suites.chooser-158.summary.pass',42)]),
        ('application',c.application,[
            ('actions.2.keys',['edit','code','inputs']),('actions.3.action','inline'),
            ('actions.4.status','completed'),('staleRejected',False),('sameRevision',False),
            ('recovered',False),('executed.2','42'),('docs.0','line'),('inference',True)]),
        ('profiles',c.profiles,[
            ('0.results.mode','session'),('0.calls.2.keys',['code']),('1.results.sizes.1.2','41'),
            ('0.results.sizes.1.0',219),('0.fixture',False),('1.executable','chrome.exe')]),
        ('state',c.state,[
            ('executed.0.refused',False),('executed.1.persisted','0'),('executed.2.modeDenied',False),
            ('executed.2.received.zero',False),('executed.2.received.available',0),
            ('executed.2.printOnly.saved',True),('executed.3.bun',['second.csv']),('actions.5.status','completed')]),
        ('effects',c.effects,[
            ('rows.0.id',2),('rows.0.after',None),('rows.0.before','cost1'),('rows.3.kind','data'),
            ('rows.9.question',''),('rows.54.after',4),('counts.api',58),('rows.57.after',0)]),
        ('lookups',c.lookups,[('rows.5.totals.0',101),('rows.4.equal',False),('rows.2.order',[1,0])]),
        ('review',c.review,[
            ('rows.0.type',2),('rows.0.found',[]),('rows.1.control',['SRC02']),('rows.0.good','a'*64),
            ('checks.0.ok',False),('rows.0.detected',False),('rows.0.id','SRC02')]),
        ('selection',c.selection,[
            ('issued.single.rows.0.actual','edit'),('issued.batch.rows.0.ok',False),
            ('priorReceipt','changed'),('issued.single.passed',96),
            ('issued.batch.tag',c.prior.OLD)]),
        ('arguments',c.arguments,[
            ('host.paired',1),('sameRevision',False),('cases.2.stdout','37'),('host.orders.2.0',21),
            ('render.cases.1.panels',2),('render.cases.2.rows',0),('render.requests',['tools/call']),
            ('render.cases.5.expansion.1',0),('render.cases.3.stable',False),('render.widget','0'*64)]),
        ('timing',c.timing,[
            ('rows.1.order','AB'),('rows.2.A.ms',-1),('rows.1.B.version','old'),('rows.1.number',1)])
    ]
    count=0
    for name,fn,changes in cases:
        source=c.load(c.ROOT/'evidence'/(name+'-158.json'))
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
