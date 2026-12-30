"""Corrupt one observation at a time. The semantic checks run without file hashes."""
import sys,copy
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_155 as c

def main():
    if not __debug__:raise RuntimeError('Run without -O')
    groups={
        'selection':(c.verify_projects,[
            ('after.results.0.found','numpy'),('after.results.0.language','node'),
            ('after.results.37.version','1.2.3'),('after.results.39.env','native'),
            ('after.results.26.found','bpy'),('after.contract.environmentOnly',False),
            ('after.contract.incomplete',False),('after.contract.wrongRoot',False),
            ('after.contract.projectDisabled',False),('after.contract.concurrent',False)]),
        'project-lookup':(c.real,[
            ('after.answers.0.same',False),('after.answers.1.version','5.2.0'),
            ('after.answers.5.name','bpy'),('after.answers.7.proposal',True)]),
        'release-decisions':(c.choices,[
            ('tests.actions.results.0.forbidden',True),('tests.candidate.results.14.actual','catalog'),
            ('tests.guards.results.0.query','other'),('tests.fit.results.35.ok',False),
            ('tests.specialty.results.7.many','incorrect'),('quick.0.asked',1)]),
        'release-approval':(c.process,[
            ('transaction.3.sourceHash',c.NEW),('market.marketplace.sessions',1),
            ('suites.contract.summary.fail',1),('market.injection.rows.0.received',['unrequested']),
            ('market.commands.unchanged',False)]),
        'project-cost':(c.timing,[
            ('final.summary.mixed.wins',0),('final.rows.plain.0.order',[1,0]),
            ('final.warm',False),('final.input','0'*64),('exploratory.inventory',c.NEW)]),
    }
    count=0
    for name,(check,variants) in groups.items():
        baseline=c.load(c.ROOT/'evidence'/(name+'-155.json'))
        check(c.ROOT,baseline)
        for path,bad in variants:
            data=copy.deepcopy(baseline)
            parts=[int(x) if x.isdigit() else x for x in path.split('.')]
            slot=data
            for k in parts[:-1]:slot=slot[k]
            assert slot[parts[-1]]!=bad,path
            slot[parts[-1]]=bad
            try:check(c.ROOT,data)
            except AssertionError:count+=1
            else:raise AssertionError('defect not caught: '+path)
    assert count==30
    print('Rejected invalid observations:',count)
if __name__=='__main__':main()
