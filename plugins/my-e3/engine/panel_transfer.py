"""Revalidate a saved trajectory after a local change in contact logic.

This shortcut belongs only to ordinary scenario/plant runs. Both the reference
interpreter and the emitted paths must give their original demands for *every*
distinct sampled state. Timed storage, order, sources, stimuli and the plant
stay fixed. By induction the next wake and the mechanical feedback are then
the same. An added state variable or a single different input restarts the
whole case. Hardware failure, dimensioning and cold replay never use the test.
"""
from . import formula as F
from .common import digest
from .panel_control import body,parse
from .panel_wired import path_level

PREDICATES=('expr','required','intent','reset','admit')


def describe(m,ctrl):
    compiled=ctrl['_compiled']
    rules={}
    shape={}
    activity={}
    for name,q in m['logic'].items():
        if name not in compiled.rows:
            shape[name]=q
            continue
        # Keep the pattern of calls to conduct(), including resets and triggers.
        shape[name]={k:None if k in PREDICATES else val for k,val in q.items()}
        slots={role:(compiled.conditions[name,role],compiled.legs[name,role])
               for role in ('SET','RESET','TRIGGER') if (name,role) in compiled.legs}
        rules[name]=dict(form={k:q[k] for k in PREDICATES if k in q},paths=slots)
        activity[name]=[sorted(slots),sorted(compiled.depends[name])
                        if q.get('behavior','comb') in ('comb','threshold') else None]
    # Inline predicates have no circuit row. Include their actual execution tree.
    direct=[tuple(e[k] for k in ('output','branch','left','right','drive','kind'))
            for e in ctrl['contacts'] if e['output'] not in compiled.rows]
    family=digest([shape,activity,compiled.cells,compiled.lines,direct,ctrl['actions'],
                   ctrl['receivers'],ctrl['_network'],ctrl['_watch'].keys,
                   [m.get(k) for k in ('inputs','order','resources','duties','external',
                                       'measures','settings','regions','modes')]])
    return family,rules


def reader(name,rule):
    form=rule['form']
    raw=form.get('intent',form['expr'])
    trees=[body(name,dict(form,expr=raw)),parse(raw)]
    if 'reset' in form:trees.append(parse(form['reset']))
    taps=[rule['paths'][kind] for kind in sorted(rule['paths'])]
    names=set().union(*(F.names(tree) for tree in trees))
    for term,_ in taps:
        names.update(term[3])
    def read(state):
        return (tuple(bool(F.ref(tree,state)) for tree in trees),
                tuple(path_level(term,group,state) for term,group in taps))
    return names,read


class Replay:
    def __init__(self,old,new,keys,sequence):
        self.rules=[]
        self.signals=[]
        positions={k:i for i,k in enumerate(keys)}
        rank={k:i for i,k in enumerate(sequence)}
        self.width=len(keys)
        self.tried=0
        self.skipped=0
        for signal,a in old.items():
            b=new[signal]
            if digest(a)==digest(b):continue
            first,old_read=reader(signal,a)
            second,new_read=reader(signal,b)
            uses=first|second
            # The saved vector is a post-sample vector. Its values must have
            # been established before evaluating this output, in both models.
            if not uses<=positions.keys() or any(rank.get(k,-1)>=rank[signal] for k in uses):
                raise ValueError('Feedback across the evaluation boundary')
            names=tuple(sorted(uses))
            self.rules.append((names,tuple(positions[n] for n in names),old_read,new_read,{}))
            self.signals.append(signal)
        self.signals.sort()

    def same(self,item,kind):
        if not item or not item.get('frames') or not item.get('samples'):return False
        if kind=='scenario' and not item['result'].get('equivalents'):return False
        for h,_,_ in item['frames']:
            x=bytes.fromhex(h)
            if len(x)!=self.width:return False
            for names,indices,before,after,answers in self.rules:
                values=tuple(bool(x[i]) for i in indices)
                if values not in answers:
                    self.tried+=1
                    context=dict(zip(names,values))
                    answers[values]=before(context)==after(context)
                if not answers[values]:
                    self.skipped+=1
                    return False
        return True


def reference(run,m,ctrl):
    compiled=ctrl.get('_compiled')
    if (compiled is None or ctrl.get('_watch') is None or compiled.positions or compiled.drivers or
        any(ctrl.get(k) for k in ('_experiment','_probes','_hardware_time'))):return None
    family,rules=describe(m,ctrl)
    snapshot=run.step('trace_family',family,lambda:dict(basis=ctrl['_basis'],rules=rules))
    if snapshot['basis']==ctrl['_basis'] or snapshot['rules'].keys()!=rules.keys():return None
    try:
        check=Replay(snapshot['rules'],rules,ctrl['_watch'].keys,m['order'])
    except ValueError:
        return None
    return snapshot['basis'],check
