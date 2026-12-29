"""Prove that semantically invalid receipts fail independently of the manifest."""
from pathlib import Path
import sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_154 as c

def main():
    if not __debug__:raise RuntimeError('Run without -O')
    root=c.ROOT
    def part(key):return c.load(root/'evidence'/(key+'-154.json'))
    def verify(kind,d):
        if kind=='release-scope':c.scope(root,d,part('data'),part('integrations'))
        else:{'paired':c.measure,'release-approval':c.acceptance,
              'release-decisions':c.choices,'release-display':c.display}[kind](root,d)
    count=0
    def rejected(kind,path,change):
        nonlocal count
        d=part(kind)
        row=d
        for k in path[:-1]:row=row[k]
        key=path[-1]
        assert row[key]!=change,(kind,path)
        row[key]=change
        try:verify(kind,d)
        except AssertionError:count+=1;return
        raise AssertionError((kind,path))
    for key in ('paired','release-approval','release-scope','release-decisions','release-display'):verify(key,part(key))
    cases={
      'release-decisions':[
       (('candidate','results',0,'actual'),'script_path'),(('actions','results',0,'batch'),'edit'),
       (('actionsBefore','results',0,'query'),'different'),(('other','specialty','results',14,'got'),'ortools'),
       (('quick','rows',0,'asked'),1)],
      'release-approval':[
       (('chains','results','edit','value','versions'),[1,1]),(('chains','waitedEdit','version'),1),
       (('chains','results','checkpoint','value','executions'),2),(('chains','results','pages','value','last'),8),
       (('chains','results','advice','value','blocked',0),False),(('chains','results','stream','value','bytes'),36003),
       (('guides','results','read','value','zero'),False),(('lifecycle','review','probe','executions'),2),
       (('market','routes','calls'),35),(('transaction',3,'version'),'1.0.54'),(('cost','rows',0,'after','digests'),0)],
      'release-scope':[
       (('revision','final','cases',0,'reopen'),False),(('revision','final','cases',3,'exposed'),True),
       (('preflight','transfer','rows',3,'observed'),[True,False]),(('guest','isolated-sql','exit'),1),
       (('libraries','195','observed'),None)],
      'release-display':[
       (('indent','Issued','rows',0,'shown'),'if (ok) {\\n  run() }'),(('browser','rows',0,'panes','cell','copy'),False),
       (('browser','rows',0,'panes','archive','tokens'),0),(('reopen','idle','sizeChanges'),1),
       (('motion','results',1,'ok'),False),(('edge','focus'),False)],
      'paired':[
       (('rows',0,'order'),[]),(('rows',7,'answers','0s',0),'bogus'),(('summary','beforeAfterSingle','wins'),20),
       (('summary','beforeAfterBatch','median_pair_percent'),99.5)]
    }
    for k,items in cases.items():
        for path,new in items:rejected(k,path,new)
    assert count==31
    print('Native 1.0.54:',count,'contradictory receipts rejected')
if __name__=='__main__':main()
