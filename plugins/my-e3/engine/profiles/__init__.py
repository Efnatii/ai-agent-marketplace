"""Read-only application adapters. Projects declare data and roles, never import paths."""
from ..common import ensure


def selected(m):
    """No feeder-name heuristic. An absent test profile creates no implicit inputs."""
    from . import transfer
    return transfer.capabilities(m)


def plant(m,required=False):
    if selected(m)['rig']:
        from .transfer import plant as rig
        return rig
    ensure(not required,'Стенд не заявлен в данных этой задачи')
    return None


def describe(m):
    spec=selected(m)
    loops=[k for k,q in m.get('scenarios',{}).items()if q.get('field')]
    categories=sorted({q['category'] for q in m.get('modes',{}).values() if q.get('category')})
    names=[spec['id']] if any(spec[k] for k in ('rig','energy')) else []
    return dict(adapters=names,role_driven=list(sorted(loops)),criteria_categories=categories,
                inputs=len(m.get('inputs',{})),outputs=len(m.get('logic',{})),
                external_code=False,read_only=True)


def observation_inputs(m,voltages):
    from . import transfer
    return transfer.reserve_inputs(m,voltages)


def outages(m):
    if not selected(m)['rig']:return {}
    from .transfer import histories
    return histories(m)


def electrical(m,b):
    if not selected(m)['energy']:return {}
    from .transfer.energy import electric
    return electric(m,b)


def measurements(m,results):
    if not results.get('bench'):return {}
    plant(m,required=True)
    from .transfer.metrics import metrics
    return metrics(m,results)


def constraints(m,b,seen):
    if not selected(m)['energy']:return {}
    from .transfer.engineering import evaluate_constraints
    return evaluate_constraints(m,b,seen)


def delivery_paths(m,results):
    if not results.get('bench'):return []
    plant(m,required=True)
    from .transfer.transfer_chain import analyse
    return analyse(m,results)
