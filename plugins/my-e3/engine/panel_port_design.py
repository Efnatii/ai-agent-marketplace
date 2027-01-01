"""Lossless physical-channel lower bounds and explicit counterexamples.

A declared point-to-point pair represents one independent binary state.  A
multiplexed protocol, two readbacks of the same bit and a wired OR are not the
same contract.  Plans below cost abstract pair slots only. They neither assign
conductors nor change the port, the accepted plan or a check result.
"""
from collections import defaultdict


def distinguish(ports, row):
    # Only independently declared Boolean *inputs* can be given arbitrary
    # levels without solving the application. Do not infer independence from
    # different labels on two expressions or from a manufacturer's family.
    point = ports.get(row, {})
    if point.get('direction') != 'through':
        return None
    signal = point.get('expression')
    if not isinstance(signal, str) or not signal:
        return None
    return signal


def project(model, banks, lead=()):
    """Minimum changed pair slots for full point-to-point segregation.

    The stored assignments can preserve at most one original occupant at
    every used index.  Keeping the first (stable id), filling gaps in ascending
    order, and extending with a second bank attains both independent bounds.
    'same_as' is resolved and validated upstream, never inferred here.
    """
    sources = model.get('inputs', {})
    ports = model.get('external', {})
    used_locally = {z['id'] for z in lead if z.get('local') or z.get('downstream')}
    tables = []
    for bank in sorted(banks, key=lambda x:x['test']):
        size = bank['size']
        by_slot = defaultdict(list)
        remaining = []
        aliases = {}
        original = {}
        for item in bank['items']:
            k = item['interface']
            if item.get('same_as'):
                aliases[k] = item['same_as']
                continue
            original[k] = item.get('slot')
            if original[k] is None:
                remaining.append(k)
            else:
                by_slot[original[k]].append(k)
        fixes = []
        retained = {}
        ambiguous = []
        for slot, members in sorted(by_slot.items()):
            ordered = sorted(members)
            retained[ordered[0]] = ('present', slot)
            remaining.extend(ordered[1:])
            if len(ordered) < 2:
                continue
            # One-hot words on distinct transit inputs are indistinguishable
            # after a naive OR and also after a naive AND. No real states
            # are asserted to have occurred in the commissioned equipment.
            signals = [distinguish(ports, k) for k in ordered]
            independent = (len(set(signals)) == len(ordered) and
                           all(k in sources and sources[k].get('kind') == 'external'
                               and sources[k].get('domain') == 'DRY' for k in signals))
            ambiguous.append(dict(slot=slot, interfaces=ordered, signals=signals,
                independent_inputs=independent, local=sorted(used_locally.intersection(ordered)),
                example=(dict(primary_only=signals[0], alternative_only=signals[1],
                              equal_or=True, equal_and=False) if independent else None)))
        spare = (i for i in range(1, size+1) if i not in by_slot)
        extra = 0
        for k in sorted(remaining):
            slot = next(spare, None)
            if slot is None:
                extra += 1
                retained[k] = ('additional', extra)
            else:
                retained[k] = ('present', slot)
        for k, point in sorted(retained.items()):
            group, slot = point
            fixes.append(dict(interface=k, slot=slot, bank=group, before=original[k],
                              changed=group!='present' or original[k]!=slot))
        distinct = len(original)
        distinct_slots = len(set(retained.values()))
        necessary = max(0, distinct-size)
        minimal_change = distinct-len(by_slot)
        moved = sum(v['changed'] for v in fixes)
        complete = (extra==necessary and distinct_slots==distinct and moved==minimal_change
                    and all(parent in retained for parent in aliases.values()))
        tables.append(dict(test=bank['test'], bundle=bank['bundle'], ref=bank['ref'],
            size=size, distinct=distinct, aliases=aliases, extra=extra, changed=moved,
            minimum_extra=necessary, minimum_changes=minimal_change,
            ambiguous=ambiguous, placement=fixes, optimal=complete,
            unchanged_satisfies=bank.get('passed') is True and not moved and complete,
            physical_approval=False, applied=False))
    return tables
