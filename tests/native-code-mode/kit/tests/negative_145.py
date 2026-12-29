"""Mutation tests. Deliberately give the verifier false positive results."""
from copy import deepcopy
import sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from check_145 import ROOT,load,verify_effect
def test():
    assert __debug__
    raw=load(ROOT/'evidence/effects-145.json')
    verify_effect(raw['new'])
    errors=[]
    def reject(name,x):
        try:verify_effect(x)
        except AssertionError:errors.append(name)
        else:raise AssertionError('Missed '+name)
    for key in raw['new']['cases']:
        changed=deepcopy(raw['new'])
        b=changed['cases'][key]['runs'][1]
        b.update(added='',stdout='Запуск завершён.',exit=0,confirmed=True)
        reject(key+'-status-only',changed)
        changed=deepcopy(raw['new'])
        b=changed['cases'][key]['runs'][2]
        b['stdout']=b['stdout'].replace('/v2/','/v1/')
        reject(key+'-old-revision',changed)
    rec=deepcopy(raw['new'])
    rec['counter'][-1]['observed'].append(rec['counter'][-1]['observed'][-1])
    reject('double-invocation',rec)
    rec=deepcopy(raw['new'])
    rec['counter'][2]['stdout']=rec['counter'][1]['stdout']
    reject('old-output',rec)
    rec=deepcopy(raw['new'])
    rec['counter'][3]['observed'][-1]='1/beta/73/3'
    reject('wrong-dependency',rec)
    assert len(set(errors))==17
    from check_145 import verify_routing
    route=load(ROOT/'evidence/routing-145.json')
    verify_routing(ROOT/'tests',route)
    for label,mutate in [
        ('stale-wrapper',lambda r:r['after']['rows'][0].update(one='python')),
        ('switched-group',lambda r:r['after']['rows'][0].update(batch=None)),
        ('wrong-hint',lambda r:r['after']['rows'][-1].update(one='node',batch='node')),
        ('expired',lambda r:r['after']['timing'][0].update(actual=[295000,None])),
        ('changed-expected',lambda r:r['after']['rows'][1].update(expected='node',one='node',batch='node')),
        ('duplicates',lambda r:r['after']['rows'].__setitem__(2,r['after']['rows'][0])),
        ('no-holdout',lambda r:r['retained'].pop()),
    ]:
        x=deepcopy(route)
        mutate(x)
        try:verify_routing(ROOT/'tests',x)
        except AssertionError:errors.append(label)
        else:raise AssertionError('Missed '+label)
    assert len(set(errors))==24
    print('Ошибочные записи отклонены',len(errors))
if __name__=='__main__':test()
