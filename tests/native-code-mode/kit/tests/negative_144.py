"""Mutation tests. Deliberately give the verifier false positive results."""
from copy import deepcopy
from check_144 import ROOT,load,verify_effect
def test():
    assert __debug__
    raw=load(ROOT/'evidence/effects-144.json')
    verify_effect(raw['old'],True)
    verify_effect(raw['new'],False)
    errors=[]
    def reject(name,x):
        try:verify_effect(x,False)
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
    print('Ошибочные записи отклонены',len(errors))
if __name__=='__main__':test()
