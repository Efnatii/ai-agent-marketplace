"""Independent observation at the output of the last switching element.

A dry circuit is tested for continuity only. A receiver fed from a rail
requires a return and that same source, with its actual supply state.
No voltage, current rating or remote acknowledgement is inferred here.
"""
from collections import Counter,defaultdict
from .common import digest


def destinations(data):
    loads=defaultdict(list)
    contacts=defaultdict(list)
    for q in data.get('power_components',()):
        if q['kind']=='load':loads[q['signal']].append(q)
    for q in data.get('service_pairs',{}).get('rows',()):
        contacts[q['signal']].append(q)
    circuits={q['signal']:q for q in data.get('circuits',())}
    for name in sorted(set(loads)|set(contacts)|{k for k,v in circuits.items() if v['supply']=='DRY'}):
        item=circuits.get(name,{})
        dry=item.get('supply')=='DRY'
        receivers=contacts[name] if dry else loads[name]
        issues=[]
        pair=data['supply_map'].get(item.get('supply'),{}).get('pair')
        if not item or not item.get('source') or not item.get('request'):issues.append('boundary')
        if not receivers:issues.append('recipient')
        if dry:
            if loads[name] or item.get('back'):issues.append('mixed')
            if any(not r.get('isolated') or (r['source'],r['end'])!=(item['source'],item['request'])
                   for r in receivers):issues.append('terminal')
        else:
            if contacts[name]:issues.append('mixed')
            if (not pair or list(pair)!=[item.get('source'),item.get('back')] or
                any(r.get('supply')!=item.get('supply') or r.get('invert') for r in receivers)):
                issues.append('rail')
        yield dict(signal=name,type='contact' if dry else 'supply',supply=item.get('supply'),
             supply_node=item.get('source'),end=item.get('request'),back=item.get('back'),
             kind=item.get('kind'),loads=[x['id'] for x in receivers],issues=issues,
             verified=False,refs=item.get('refs',[]),protected=any(
                 x['id'] in data.get('service_currents',{}).get('cutoffs',{}) for x in receivers))


class ReceiverScan:
    def __init__(self,data):
        self.known=set(data.get('frame_signals',()))
        self.routes={p['signal']:p for p in destinations(data)}
        self.stats={}
        self.cases={}
        self.opened={}
        for key,c in self.routes.items():
            if key not in self.known:c['issues'].append('unknown_signal')
            if c['type']=='supply' and c['supply'] not in self.known:c['issues'].append('unknown_rail')
            self.stats[key]=dict(c,frames=0,on=0,different=0,ambiguous=0,periods=[])

    def observe(self,case,at,until,state,net,sources):
        # Crucially, opposite sides of a break are never joined for this test.
        dry_source=defaultdict(set)
        for q in self.routes.values():
            if q['type']=='contact' and q['supply_node']:dry_source[net[q['supply_node']]].add(q['signal'])
        idx=self.cases.setdefault(case,dict(period=case,steps=0,duration=0))
        idx.update(steps=idx['steps']+1,duration=until)
        for key,p in self.stats.items():
            if any(k in p['issues'] for k in ('boundary','rail','mixed','unknown_signal','unknown_rail')):continue
            supply,pin=p['supply_node'],p['end']
            src,tgt=net[supply],net[pin]
            conduct=src==tgt
            if p['type']=='contact':
                alien=bool(sources.get(tgt) or sources.get(src) or
                       (dry_source.get(tgt,set())|dry_source.get(src,set()))-{key})
                active=conduct
            else:
                return_net=net[p['back']]
                alien=bool(sources.get(tgt,set())-{supply} or sources.get(return_net) or
                           src==return_net or tgt==return_net or dry_source.get(tgt))
                active=conduct and bool(state.get(p['supply'],False)) and tgt!=return_net
            expected=bool(state.get(key,False))
            p['frames']+=1
            p['on']+=int(active)
            p['different']+=int(active!=expected)
            p['ambiguous']+=int(alien)
            if active or active!=expected or alien:
                flags=(case,active,expected,alien)
                prev=self.opened.get(key)
                if prev is not None and prev[0]==flags and prev[1]['until']==at:
                    prev[1]['until']=until
                    continue
                rec=dict(period=case,start=at,until=until,conducting=active,reference=expected,alien=alien)
                self.opened[key]=(flags,rec)
                p['periods'].append(rec)
            else:self.opened.pop(key,None)

    def finish(self):
        if not self.stats:return
        records=list(self.stats.values())
        cases=list(self.cases.values())
        n=sum(c['steps'] for c in cases)
        for p in records:
            p['seen_both']=0<p['on']<p['frames']
            p['consistent']=(False if p['ambiguous'] or p['different'] else
                 None if p['issues'] or not n or p['frames']!=n else True)
        counts=Counter(r['consistent'] for r in records)
        stats=dict(points=len(records),loads=sum(r['type']=='supply' for r in records),
              dry=sum(r['type']=='contact' for r in records),frames=n,periods=len(cases),
              comparisons=sum(r['frames'] for r in records),both=sum(r['seen_both'] for r in records),
              matched=counts[True],failed=counts[False],missing=counts[None],
              different=sum(r['different'] for r in records),ambiguous=sum(r['ambiguous'] for r in records),
              protected=sum(r['protected'] for r in records),approval=False)
        return dict(summary=stats,rows=records,cases=cases,receipt=digest([stats,records,cases]),
                    scope='path_to_receiver_or_dry_pair',load_test=False)
