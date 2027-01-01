"""Radial coordination screen from published magnetic tolerance bands.

A window describes one and the same phase current, no preload, all
apparatus healthy. It is neither an energy-discrimination table nor proof
of interruption. Trial references cannot replace a declared reference.
"""
from functools import lru_cache
import json
from .common import ROOT,ensure


@lru_cache(None)
def catalogue():
    book=json.loads((ROOT/'resources'/'catalogues'/'mcb-profiles.json').read_text('utf-8'))
    ensure(book['version']==1,'Неизвестная редакция кривых защиты')
    rows={}
    for family in book['families']:
        for sku,poles,curve,amps in family['products']:
            ranges={k:[round(v*amps,6) for v in values[curve]] for k,values in family['bands'].items()}
            ensure(sku not in rows and ranges and all(0<x<y for x,y in ranges.values()),
                   'Повтор или неопределённый диапазон '+sku)
            rows[sku]=dict(article=sku,series=family['name'],poles=poles,curve=curve,amps=amps,
                platform=family['platform'],ratings=family.get('ratings'),
                magnetic_a=[min(p[0] for p in ranges.values()),max(p[1] for p in ranges.values())],
                ranges=ranges,sources=family['sources'],frequency=family['frequency_hz'],
                magnetic_max_ms=family.get('limit_ms'),reference_c=family.get('reference_c'))
    return rows


def choice(d):
    sku=d.get('candidate')
    if d.get('kind')!='breaker' or not str(d.get('domain','')).startswith('AC'):return
    # Ambiguous choices remain alternatives, not a silent vendor substitution.
    def eligible(c):
        return all(d.get(key)==c[key] for key in ('curve','amps','poles'))
    if sku:
        candidate=catalogue().get(sku)
        if not candidate or not eligible(candidate):return
        options=[candidate]
    else:
        options=[c for c in catalogue().values() if eligible(c)]
    if not options:return
    return dict(id=d['id'],label=d['label'],article=sku,domain=d['domain'],candidate_only=not bool(sku),
                lower=min(t['magnetic_a'][0] for t in options),upper=max(t['magnetic_a'][1] for t in options),
                options=options,confirmed=False,
                pending=['installation_voltage','breaking_capacity','accessories','temperature','supply_approval'])


def compare(pair,first,last):
    upstream=first.get('lower')
    electronic=upstream is None
    if electronic:upstream=min(first['short_a'][0],first['instant_a'][0])
    first_instant=first['instant_a'][0] if electronic else first['lower']
    last_max=last['upper']
    last_min=last['lower']
    clearance=round(upstream-last_max,6)
    common=round(first_instant-last_max,6)
    overlap=[max(last_min,first_instant),last_max] if last_max>first_instant else []
    # A possible failure ordering, never proof of simultaneous tripping:
    # above upstream pickup yet below the latest downstream pickup.
    probe=round(sum(overlap)/2,6) if overlap else None
    paths=[dict(profile=r['profile'],radial=bool(r['radial']),root=r['root']) for r in pair['paths']]
    return dict(first=pair['first'],last=pair['last'],up=first['label'],down=last['label'],
        up_kind='electronic' if electronic else 'thermal_magnetic',radial=all(t['radial'] for t in paths) and bool(paths),
        paths=paths,down_pickup_a=[last_min,last_max],up_first_a=upstream,up_instant_a=first_instant,
        gap_a=clearance,instant_gap_a=common,probe_a=probe,overlap_a=overlap,
        tested_window_a=[last_max,upstream] if clearance>0 else [],
        provisional=bool(first.get('candidate_only') or last['candidate_only']),
        refs=pair.get('refs',[]),approval=False)


def study(network,pairs,grade):
    contacts={}
    for device in network['devices']:
        if record:=choice(device):contacts[device['id']]=record
    if not contacts:return
    grade=grade or {}
    known={row['id']:row for row in grade.get('plates',()) if not row['errors']}
    held={(g['up'],g['down']) for g in grade.get('pairs',())}
    results=[]
    open_pairs=[]
    for p in pairs:
        if (p['first'],p['last']) in held:continue
        a=known.get(p['first']) or contacts.get(p['first'])
        b=contacts.get(p['last'])
        if a and b:results.append(compare(p,a,b))
        else:open_pairs.append([p['first'],p['last']])
    return dict(devices=list(contacts.values()),checks=results,unsupported=open_pairs,
         scope='Общий ток фазы при радиальном питании. Границы открытые. '
               'Учтён разброс порогов. Нужны токи КЗ, полное время отключения, характеристики обоих аппаратов и таблицы изготовителя.',
         approval=False)
