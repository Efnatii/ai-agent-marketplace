"""Mutation tests for the deployment. Rejection has to be observable for each original failure."""
from pathlib import Path
import copy,sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_149 as c
def run():
    assert __debug__
    e=c.ROOT/'evidence';t=c.ROOT/'tests'
    def read(name):return c.load(e/(name+'-149.json'))
    display=read('desktop');project=read('project');cli=read('market')['marketplace']['cli']
    rt=read('runtime-and-csv');csv=read('csv')
    p,b,d=map(read,['paired','balanced','call-layer'])
    def timings(x):c.compare(x[0],x[1],x[2],t,e,cli)
    def runtime(x):c.metrics(x[0],x[1],t)
    def screen(x):c.display(x,cli)
    def source(x):c.project(x,cli)
    tests=0
    def reject(check,subject,key,value):
        nonlocal tests
        a=copy.deepcopy(subject)
        row=a
        for n in key[:-1]:row=row[n]
        assert row[key[-1]]!=value,key
        row[key[-1]]=value
        try:check(a)
        except AssertionError:tests+=1;return
        raise AssertionError('Missed mutation '+str(key))
    runtime([rt,csv]);screen(display);source(project);timings([p,b,d])
    for key,value in [
      (['cases','batch-tab6-reportwait','hasFile'],False),(['checks','home','captions',0],'Код · text'),
      (['cases','batch-tab1-savedfirst','heading'],'Команда'),(['cases','history-view-first','peak'],36),
      (['cases','batch-tab15-ps','denial'],False),(['checks','report','argsVisible'],True),
      (['baseline','cases','batch-tab6-reportwait','hasFile'],True),(['cases','batch-tab11-viewdone','masked'],True),
      (['checks','restore','output'],False),(['cases','batch-tab0-code','heading'],'Код · text')]:reject(screen,display,key,value)
    for key,value in [
      (['privatePython'],'3.12.13'),(['choices',2],'index.update'),(['choices',9],'bpy'),(['underProject'],False),
      (['views',1,'title'],project['views'][0]['title']),(['views',1,'waiting'],False),(['views',2,'literal'],True),
      (['views',7,'sourceKind'],'content'),(['views',6,'arguments'],5),(['views',10,'runtime'],'Node.js'),
      (['states',1,2,2],1)]:reject(source,project,key,value)
    for key,value in [
      ([0,'current','measurements','native',0,'wall'],1),([0,'runtimes','rows','julia','executor'],'python.exe'),
      ([0,'runtimes','inventory'],c.NEW),([1,'records','current','rows',0,'order'],[]),
      ([1,'referenceResult','changes','K-17259',1],None)]:reject(runtime,[rt,csv],key,value)
    for key,value in [
      ([0,'rows',0,'A','version'],c.V),([1,'rows',0,'B','calls'],9),
      ([1,'rows',1,'order'],'AB'),([2,'groups','control',0,'A','ms'],0),
      ([2,'groups','batch',0,'A','inside'],[0]),([0,'statistics','control','threshold'],True)]:
        reject(timings,[p,b,d],key,value)
    print('Проверено отклонение',tests,'подмен исходных фактов и итогов.')
if __name__=='__main__':run()
