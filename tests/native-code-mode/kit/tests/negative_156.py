"""Corrupt one observation at a time. The semantic checks run without file hashes."""
import sys,copy
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_156 as c

def main():
    if not __debug__:raise RuntimeError('Run without -O')
    groups={
        'chains':(c.chains,[
            ('groups.tab.result.results.total.sum','9.8'),
            ('groups.tab.result.results.table.match.delta',1),
            ('groups.tab.result.results.objects.fork',0),
            ('groups.tab.calls.0.status','failed'),
            ('groups.docs.result.results.documents.cached',True),
            ('groups.docs.result.results.index.page',1),
            ('groups.docs.result.results.index.cell','B3'),
            ('groups.docs.result.results.engineering.incomplete',0),
            ('groups.recipe.result.results.recipes.duplicate',1),
            ('groups.recipe.result.results.resume.updated',42),
            ('groups.recipe.result.results.params.changes',4),
            ('groups.views.result.results.error.received',False),
            ('groups.views.result.results.gallery.bytes',0),
            ('groups.views.inference',True)]),
        'display':(c.display,[
            ('issued.reports.8.measured.0',2),('replay.reports.9.measured.1',2),
            ('issued.reports.8.st.0',0),('issued.reports.9.rowText.1','bad'),
            ('issued.checks.17.sample.texts.0','mutated literal'),
            ('issued.checks.39.sample.columns.1',2),('reopen.observations.0.stable',False),
            ('motion.results.0.focus',False),('all.results.0.excess',1),
            ('lines.results.0.width',32),('edge.focus',False),('indent.safety.quotedTab',False)]),
        'release-approval':(c.process,[
            ('market.marketplace.accepted',False),('transaction.3.version','1.0.56'),
            ('market.injection.rows.0.received',['unexpected']),
            ('market.commands.unchanged',False)])
    }
    count=0
    for name,(check,variants) in groups.items():
        baseline=c.load(c.ROOT/'evidence'/(name+'-156.json'))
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
