"""Keep links to actual samples. Repeated views of one sample are not failures of different devices."""
from collections import defaultdict

from .common import digest


def electrical_observations(data,findings):
    """Group by original matrix and row within this revision, never by numerical similarity.

    Stable evidence fingerprints intentionally omit local row numbers and the
    list of other queries. A change of a measurement must invalidate a repeated
    failure even if its count and summary string have not changed.
    """
    targets={x['id']:x for x in findings}
    observations={}
    keys=defaultdict(list)
    missing=defaultdict(int)

    def add(target,source,index,kind,passed,reading):
        if target not in targets:return
        k=(source,index)
        row=observations.setdefault(k,dict(source=source,index=index,kind=kind,passed=passed,
                                          reading=reading,checks=[]))
        if target not in row['checks']:
            row['checks'].append(target)
            keys[target].append(digest([source,passed,reading]))
            if passed is None:missing[target]+=1

    for view in data.get('operating_limits',[]):
        if not view['base'] or view['regime']=='all':continue
        target='audit.LOAD_BANK' if view['regime']=='permitted' else 'load.'+view['family']+'.'+view['regime']
        source=view['basis']
        if source!='sized_electrical' and target=='audit.LOAD_BANK':continue
        for index in view.get('failed_indices',[]):
            sample=data[source][index]
            reading={k:sample[k]for k in ('family','mode','area','profile','unit','line','pole','delta',
                    'current_a','limit_a','ratio','exceeded','phases')if k in sample}
            add(target,source,index,'load',sample['passed'],reading)
    for i,v in enumerate(data.get('voltage_limits',[])):
        if v['passes_range'] is True:continue
        add('audit.SUPPLY_RANGE','voltage_limits',i,'voltage',v['passes_range'],
            {k:v.get(k)for k in ('id','lo','hi','catalog_min','catalog_max','ms','source','title','basis')})
    for i,v in enumerate(data.get('adjacent_protections',[])):
        if v['long_time_reserve'] is True:continue
        add('audit.COORD','adjacent_protections',i,'coordination',v['long_time_reserve'],
            {k:v.get(k)for k in ('first','last','upstream','downstream','i_up','i_down','delta','paths')})
    for target,samples in keys.items():
        record=targets[target]
        record['observed_key']=digest(sorted(samples))
        record['linked_rows']=len(samples)
        record['unknown_rows']=missing[target]
    return list(observations.values())
