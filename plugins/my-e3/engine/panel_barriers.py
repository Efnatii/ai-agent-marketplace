"""Assess a locally masked term against other poles in the *emitted* branch.

Keeping the command history intact, compare a conductive path with the
same path biased toward its nominal cofactor. At most one *other* moving
group can jam. A counterexample protects a useful interlock from removal.
A lack of examples never authorizes its removal.
"""
from collections import Counter,defaultdict
from .panel_wired import Compiled,path_level


def cases(data):
    for case in data['scenarios']:
        if (case.get('plant_events') or not case['passed'] or case['uncertain'] or
                case['equivalents'] is not True):continue
        c=defaultdict(int)
        for step in case['trace']:
            c.update(step['delta'])
            yield case['id'],step['t'],c.copy()


def signatures(board,slot,samples):
    ids=list(board.conditions[slot][3])
    result={}
    for label,t,frame in samples:
        values=board.projection(slot,frame)
        key=bytes(values[k]for k in ids)
        if key not in result:result[key]=(label,t,{k:bool(values[k]) for k in ids})
    return list(result.values())


def search(board,slot,frames,source,fixed):
    term=board.conditions[slot]
    contacts=board.legs[slot];ids=board.contact_ids[slot]
    groups=defaultdict(list)
    observed=[key for key,leg in zip(ids,contacts)if leg[2]==source]
    if not observed or source==term[2]:return
    for key,leg in zip(ids,contacts):
        p=board.parts[key]
        if leg[2]!=source:
            groups[p['owner'],p['group_no']].append((key,leg[5]))
    protected=set(board.parts[k]['owner']for k in observed)
    configurations=[(None,None,{})]
    for (owner,index),pins in groups.items():
        if owner in protected:continue
        for level in (False,True):
            # path_level receives the position of the moving arm, before
            # interpreting an NO or NC throw, not the continuity of a leg.
            configurations.append((owner,index,{k:level for k,_ in pins}))
    hits={}
    for owner,index,motion in configurations:
        for label,t,levels in frames:
            if levels[source]==fixed:continue
            real=path_level(term,contacts,levels,ids,motion)
            # Apply the cofactor to this use of the signal, never to the
            # winding supplies of adjacent groups or to other branches.
            bypass=dict(motion)
            for pin,(_,_,cmd,power,invert,make) in zip(ids,contacts):
                if cmd==source:
                    winding=(fixed!=invert) and (power is None or levels[power])
                    bypass[pin]=winding
            variant=path_level(term,contacts,levels,ids,bypass)
            if real==variant:continue
            effect='nominal' if owner is None else 'extra_path' if variant else 'lost_path'
            if effect not in hits:
                hits[effect]=dict(case=label,at=t,group=owner,number=index,stuck=motion,
                    actual=int(real),cofactor=int(variant),state=levels)
            if owner is None:break
    return dict(branch=slot[1],pins=observed,constant=int(fixed),patterns=len(frames),
                peers=len(configurations)-1,witnesses=hits,eligible_for_removal=False)


def analyse(model,data):
    relevant=[r for r in data['joins'] if r.get('influence',{}).get('kind')=='masked']
    if not relevant:return {},[]
    board=Compiled(model,data)
    samples=list(cases(data))
    evidence=[]
    by_sink=defaultdict(list)
    for row in relevant:by_sink[row['sink']].append(row)
    for slot in sorted(board.legs):
        if slot[0] not in by_sink:continue
        sources={leg[2]for leg in board.legs[slot]}
        wanted=[q for q in by_sink[slot[0]]if q['source']in sources]
        if not wanted:continue
        signatures_here=signatures(board,slot,samples)
        for row in wanted:
            for fixed in row['influence']['masked']:
                detail=search(board,slot,signatures_here,row['source'],bool(fixed))
                if detail:
                    # Common subexpressions can collapse two logically
                    # redundant occurrences to ONE indispensable contact.
                    merged=sorted({q['signal'] for q in data.get('inline_terms',())
                                   if q['output']==row['sink']})
                    evidence.append(dict(source=row['source'],sink=row['sink'],inline=merged,**detail))
    counts=Counter(k for r in evidence for k in r['witnesses'])
    mapped={(r['source'],r['sink']) for r in evidence}
    needed={(r['source'],r['sink'])for r in evidence if r['witnesses']}
    return dict(considered=len(relevant),direct=len(mapped),unmapped=len(relevant)-len(mapped),
        outcomes=dict(counts),protected=len(needed),patterns=sum(t['patterns']for t in evidence),
        removed=0,approval=False),evidence
