"""One ordinary pushbutton group feeding the edge and guard of ONE cell.

The physical tap is upstream of the permissive chain. A return of the
permissive while the operator holds a key cannot manufacture another edge.
This never combines two unrelated commands or any safety contact.
"""
from collections import Counter,defaultdict


def pressed_taps(m,batch):
    from .panel_operators import ways
    if 'prefix' not in m['settings']['passes']:return {}
    controls=m['settings'].get('controls',{})
    pressure=defaultdict(Counter)
    pairs=defaultdict(dict)
    separate={x for group in m['settings'].get('separate',[])for x in group}
    def count(t):
        if t[0] in ('no','nc'):
            if t[1] in controls:pressure[t[1]][t[0]]+=1
        else:
            for x in t[1:]:count(x)
    for record in batch:
        for t in record['parts']:count(t)
        pairs[record['signal']][record['branch']]=record
    taps={}
    for signal,legs in pairs.items():
        cmd=m['logic'][signal]
        if (signal in separate or cmd.get('role')!='command' or cmd.get('critical')
            or cmd.get('target') or cmd.get('group') or cmd.get('behavior')!='hold'):continue
        arm=legs.get('SET');edge=legs.get('TRIGGER')
        if not arm or not edge or len(edge['parts'])!=1 or len(arm['parts'])<2:continue
        raw=edge['parts'][0]
        if raw[0]!='no' or arm['parts'].count(raw)!=1:continue
        key=raw[1]
        cfg=controls.get(key,{})
        source=m['inputs'].get(key,{})
        if (key in separate or source.get('kind')!='button' or source.get('contact_resource')
            or source.get('contact_capacity') or source.get('contact_policy','direct')!='direct'
            or cfg.get('family')!='3SU1' or cfg.get('service')!='ordinary'
            or cfg.get('policy','direct')!='direct' or cfg.get('action')!='pressed_high'):continue
        if arm['supply']=='DRY' or (arm['supply'],arm['origin'])!=(edge['supply'],edge['origin']):continue
        cap=pressure[key]
        if any(all(c.get(k,0)>=n for k,n in cap.items()) for _,c in ways(cfg)):continue
        taps[signal]=key
        cap['no']-=1
    return taps
