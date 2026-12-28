"""Optional duplicate projection. Run from a clean interpreter with the engine path."""
import json,sys
from pathlib import Path
assert __debug__
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
from native_lab.tables import validate, records
rows=[{'Код':'A17','Количество':4,'Договор':'частное'},
      {'Код':'B28','Количество':5,'Договор':'частное'},
      {'Код':'A17','Количество':6,'Договор':'частное'}]
criteria={'key':'Код'}
base=validate(rows,criteria)
assert base==dict(count=3,ok=False,sums={},issues=[dict(kind='duplicate',key=['A17'],rows=[1,3])])
def check(rs,**kwargs):
    return validate(records(rs,None),dict(criteria,duplicate_columns=['Количество'],**kwargs))
projected=check(rows)
assert projected==dict(base,duplicate_rows={'1':{'Количество':4},'3':{'Количество':6}}),projected
assert 'Договор' not in str(projected)
assert check(rows[:2])['duplicate_rows']=={}
assert check({'rows':rows})==projected
assert validate(rows,dict(criteria,duplicate_columns='Количество'))==projected
multi=[{'a':1,'b':'A','cost':None},{'a':1,'b':'B','cost':33},{'a':1,'b':'A','qty':0},
       {'a':1,'b':'A','qty':False,'cost':'0,0'}]
valid=validate(multi,{'key':['a','b'],'duplicate_columns':['cost','qty']})
assert valid['duplicate_rows']=={'1':{'cost':None},'3':{'qty':0},'4':{'qty':False,'cost':'0,0'}}
assert [i['rows']for i in valid['issues']]==[[1,3],[1,4]]
assert validate([],{'key':'Код','duplicate_columns':['a']})['duplicate_rows']=={}
assert check(rows,sums={'Количество':'15'})['sums']['Количество']=='15'
assert len(check(rows,expected=4)['issues'])==2
for bad in [None,True,4,[],[''],['Количество','Количество'],['Количество',None],{},'опечатка']:
    try:validate(rows,dict(criteria,duplicate_columns=bad))
    except ValueError:pass
    else:raise AssertionError(bad)
for bad in [{},{'key':[]}]:
    try:validate(rows,dict(bad,duplicate_columns='Количество'))
    except ValueError:pass
    else:raise AssertionError(bad)
# Repeating a large first row must not replicate its selected values for every issue.
many=check([dict(Код='A',Количество='x'*32000)]+[dict(Код='A',Количество=i)for i in range(500)])
assert len(many['duplicate_rows'])==501
assert len(json.dumps(many,ensure_ascii=False))<100000
print('Duplicate projection, legacy structure, field filtering, composite keys, missing/null/zero/false, invalid requests and linear growth: OK')
