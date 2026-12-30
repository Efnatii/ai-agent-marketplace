"""Distinguish a raw measurement, threshold transfer and a forced boundary bit."""
from .common import fields,number,ensure
from .panel_events import prepare,input_unit


def evidence(m,data):
    rows=[]
    for n,q in sorted(m['inputs'].items()):
        if q['kind']!='analog':continue
        points=[x for x in data.get('measurements',[])if x['signal']==n]
        raw=[x for x in points if x['mode']=='measurement']
        actual=[x for x in raw if x['valid']]
        exact=[x for x in actual if not x['uncertain']]
        bounds=['lower','upper']if 'lower'in q else ['threshold']
        zones={(k+'.'if len(bounds)>1 else '')+name:next(
                (dict(case=x['case'],t=x['t'],value=x['value'],output=x['output'])
                 for x in exact if x.get(k)is not None and fn(x['value'],x[k])),None)
               for k in bounds for name,fn in [('below',lambda x,y:x<y),('at',lambda x,y:x==y),('above',lambda x,y:x>y)]}
        if len(bounds)>1:
            zones['inside']=next((dict(case=x['case'],t=x['t'],value=x['value'],output=x['output'])
                 for x in exact if q['lower']<x['value']<q['upper']),None)
        missing=[name for name,x in zones.items()if not x]
        if 'direction' not in q:missing.append('transfer')
        if 'on_invalid' not in q or not any(not x['valid']for x in raw):missing.append('invalid')
        rows.append(dict(signal=n,threshold=q.get('threshold'),unit=q.get('unit'),direction=q.get('direction'),
                    lower=q.get('lower'),upper=q.get('upper'),calibration=q.get('calibration'),raw_unit=input_unit(q),
                    hysteresis=q.get('hysteresis'),tolerance=q.get('tolerance'),samples=len(actual),
                    bits=len(points)-len(raw),uncertain=len(actual)-len(exact),invalid=len(raw)-len(actual),
                    evidence=zones,open=missing,refs=q['refs']))
    return rows


def check_samples(samples):
    ensure(isinstance(samples,list) and 1<=len(samples)<=512,'Нужны точки проверки характеристики')
    for row in samples:
        fields(row,('expected',),('value','valid'))
        ensure(type(row['expected'])is bool and type(row.get('valid',True))is bool,'Ожидается логический выход')
        if row.get('valid',True):
            ensure('value'in row,'Нужно числовое измерение')
            number(row['value'],-10**10,10**10)
        else:ensure('value'not in row,'При недостоверном измерении число не задают')


def probe(m,q):
    key=q['input'];definition=m['inputs'][key]
    if definition['kind']!='analog' or q['unit']!=input_unit(definition):
        return False,dict(input=key,unit=input_unit(definition),expected=q['unit'])
    if 'direction'not in definition:return None,dict(missing='direction',input=key)
    requests=[];status=[];details=[]
    for i,d in enumerate(q['samples']):
        if not d.get('valid',True) and 'on_invalid' not in definition:
            # An unspecified response also leaves the subsequent hysteresis state open.
            details.append(dict(index=i,missing='on_invalid'))
            status.append(None)
            break
        value=dict(unit=q['unit'],**{k:v for k,v in d.items() if k!='expected'})
        requests.append(dict(t=i,set={key:value}))
    _,trace=prepare(m,requests)
    for i,(v,s) in enumerate(zip(trace,q['samples'])):
        possible=v['possible']
        ok=(None if v['uncertain'] and s['expected'] in possible else v['output']==s['expected'])
        status.append(ok)
        details.append(dict(index=i,value=v['value'],raw=v['raw'],interval=v['interval'],valid=v['valid'],possible=possible,
                            actual=v['output'],expected=s['expected'],passed=ok))
    return (False if False in status else None if None in status else True),dict(
        input=key,points=sorted(details,key=lambda x:x['index']),unit=q['unit'],engineering_unit=definition['unit'],
        threshold=definition.get('threshold'),lower=definition.get('lower'),upper=definition.get('upper'),
        scope='Проверка заданной модели измерительного входа. Перечень точек не задаёт характеристику прибора.')
