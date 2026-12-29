"""Ensure the release checker rejects regressions, without changing any source files."""
import copy,sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import check_150 as c
def main():
    if not __debug__:raise SystemExit('Нужен обычный Python без -O')
    e=c.ROOT/'evidence'
    x=c.load(e/'paths-150.json')
    b=c.load(e/'paired-150.json')
    queries=[r['query']for r in c.load(e/'choice-148.json')['rows']]
    measure=lambda data:c.measure(data,queries)
    c.paths(x)
    measure(b)
    cases=[
        (x,c.paths,('body','complete_body'),False),
        (x,c.paths,('ordinary',2,'after',1),'openpyxl'),
        (x,c.paths,('ordinary',37,'after',2),'node'),
        (x,c.paths,('ordinary',36,'after',4),False),
        (x,c.paths,('layers','report','data',1,3),True),
        (x,c.paths,('layers','scripts','data',2,3),'111'),
        (x,c.paths,('layers','project','data',1,0),False),
        (x,c.paths,('layers','wait','waitCalls'),2),
        (x,c.paths,('layers','wait','setup'),0),
        (x,c.paths,('layers','profile','data',0,'status'),'current'),
        (x,c.paths,('layers','profile','data',1,'languages','bun'),0),
        (b,measure,('rows',0,'A','version'),'1.0.1'),
        (b,measure,('statistics','batch','A','median'),0),
        (b,measure,('rows',3,'B','calls'),20),
        (b,measure,('rows',2,'A','matched'),0)]
    for original,check,path,value in cases:
        test=copy.deepcopy(original)
        v=test
        for key in path[:-1]:v=v[key]
        assert v[path[-1]]!=value
        v[path[-1]]=value
        try:check(test)
        except AssertionError:continue
        raise AssertionError(('Ошибка осталась незамеченной',path))
    print(len(cases),'изменений отвергнуто')
if __name__=='__main__':main()
