"""Resistive snapshots between contact operations, including instantaneous source changes.

Events that share a timestamp form one topology. The simulation drives the
observed state, not the desired outputs. Coil current depends on applied voltage,
not on whether the mechanical armature has caught up yet. No inductive model.
"""
from collections import defaultdict
from . import dc


class Samples:
    def __init__(self,m,net):
        self.m=m
        self.net=net
        self.devices=sorted(net['devices'])
        self.inputs=sorted(m['inputs'])
        self.names=m['order']
        self.tags={**{k:i for i,k in enumerate(self.devices)},
                   **{'Y.'+k:i+len(self.devices) for i,k in enumerate(self.names)}}
        self.keys={}
        self.frames=[]
        self.starts=set()

    def _record(self,where,t,inputs,values):
        bits=tuple(bool(inputs[k]) for k in self.inputs)
        key=(bits,bytes(values))
        uid=self.keys.setdefault(key,len(self.keys))
        self.frames.append((where,t,uid))

    def pair(self,corner,number,i,j,rows,wave,stop):
        first=(corner,i) not in self.starts
        self.starts.add((corner,i))
        start=(corner,i,i,-1)
        change=(corner,i,j,number)
        values=bytearray(len(self.tags))
        times=defaultdict(list)
        times[stop]=[]
        if first:times[0]=[]
        for k,idx in self.tags.items():
            for t,bit in wave[k]:
                if t>=2*stop:break
                if t<stop and not first:
                    values[idx]=bit
                else:
                    times[t].append((idx,bit))
        for t,patch in sorted(times.items()):
            for p,v in patch:values[p]=v
            if t<stop:
                self._record(start,t,rows[i]['inputs'],values)
            else:
                self._record(change,t-stop,rows[j]['inputs'],values)

    def independent(self,inputs,outputs,positions,where,t):
        self._record(where,t,inputs,[bool(positions[k])for k in self.devices]+
                     [bool(outputs[k])for k in self.names])

    def state(self,key):
        bits,values=key
        inputs=dict(zip(self.inputs,bits,strict=True))
        positions=dict(zip(self.devices,map(bool,values[:len(self.devices)]),strict=True))
        outputs=dict(zip(self.names,map(bool,values[len(self.devices):]),strict=True))
        drives={ref:(inputs|outputs)[dev['drive']] for ref,dev in self.net['devices'].items()}
        return dict(inputs=inputs),dict(positions=positions,outputs=outputs,energized=drives)

    def check(self):
        keys=list(self.keys)
        worst=0
        readings=[]
        failures=defaultdict(list)
        ranges={}
        points=0
        for base in range(0,len(keys),256):
            rows,states=zip(*(self.state(k)for k in keys[base:base+256]))
            part=dc.evaluate(self.m,self.net,rows,states,full=True)
            worst=max(worst,part['peak_error'])
            points+=part['points']
            for err in part['issues']:
                failures[base+err['row']].append({k:v for k,v in err.items()if k!='row'})
            readings.extend((a['feed'],a['rail'])for a in part['readings'])
            for stat in part['matrix']:
                rec=ranges.setdefault(stat['key'],dict(key=stat['key'],units=stat['units'],issues=0))
                for family in ('calculated','observed','active'):
                    new=stat[family]
                    old=rec.get(family)
                    if not new:continue
                    rec[family]=[min(new[0],old[0]),max(new[1],old[1])] if old else new
                rec['issues']+=stat['issues']
        bad=set()
        issues=[]
        counts=defaultdict(int)
        peak=None
        curves={}
        hits=0
        for where,t,uid in self.frames:
            corner,i,j,case=where
            ma,mv=readings[uid]
            row=curves.setdefault(where,dict(start=i,end=j,corner=corner,case=case,points=[]))
            errors=failures.get(uid,[])
            row['points'].append([t,ma,mv,int(bool(errors))])
            if peak is None or ma>peak['ma']:
                peak=dict(ma=ma,mv=mv,start=i,end=j,case=case,corner=corner,at_us=t)
            if not errors:continue
            bad.add(case)
            hits+=1
            for fail in errors:
                kind=fail['reason']
                counts[kind]+=1
                if len(issues)<12 or counts[kind]==1:
                    issues.append(dict(fail,phase='switching',start=i,end=j,case=case,corner=corner,at_us=t))
        peak=peak or {}
        if peak:
            peak['reserve_ma']=round(self.m['supply']['limit_ma']-peak['ma'],6)
        return dict(ok=not failures,distinct=len(keys),frames=len(self.frames),violating=hits,
                    peak=peak,points=points,peak_error=worst,issues=issues,counts=dict(counts),
                    matrix=list(ranges.values()),curves=list(curves.values()),
                    scope='Состояния после одновременных событий. Ток катушки зависит от питания. '
                          'Без индуктивности, броска включения, дуги и дребезга.'),bad
