"""Recompute the 1.0.10 / 1.0.11 measurements without network access or credentials."""
from pathlib import Path
import hashlib
import json
import math
import random
import re
import statistics
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from compare_live import arm, check_data, digest, expected_fields, load, median, percentile, sha

MODELS = {
    'kns': 'nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free',
    'e7': 'nvidia/nemotron-3.5-lightning:free',
}
QUESTIONS = {
    'kns': '0cabbb79d7436948035e3fedefb87afcdc973bbec1cf2283cac6191b822ac386',
    'e7': '84f3cecbdb5bbe297ee6706b6369560389369fe335810592ab457a8aa1c963e9',
}
VERSIONS = ['1.0.10', '1.0.11']
ENGINES = ['native-ae2d98ebd8f01acb', 'native-2a24616c33fa7e51']


def validate_response(task, turn, model):
    """Check structured fields independently of the original driver's success flag."""
    assert task in MODELS and all(re.fullmatch('[a-f0-9]{64}',turn[k]) for k in ['answer','raw'])
    assert turn['question'] == QUESTIONS[task]
    assert 0 < turn['beforeFinalMs'] <= turn['ms']
    assert turn['inputVerified']
    check_data(task, turn)
    if task == 'kns':
        assert turn['check']['overlap'] > 0
        assert all(0<=stage['start']<=stage['end'] and stage['bytes']>0 for stage in turn['check']['events'])
    else:
        assert len(turn['calls']) == 11
        assert all(0 <= s <= e and ms >= 0 for _, s, e, ms in turn['check']['timing'])
    ep = turn['endpoint']
    assert ep['route'] == model and ep['service'] == 'standard'
    assert re.fullmatch('[a-f0-9]{64}', ep['fingerprint'])
    assert ep['inputBytes'] > 0 and ep['totalMs'] > 0
    assert turn['beforeFinalMs'] + ep['totalMs'] <= turn['ms'] + 1
    assert all(x['ms'] >= 0 for x in turn['calls'])
    usage = ep['usage']
    assert usage.get('cost', 0) == 0
    if usage:
        assert usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens']
        assert 0 < usage['prompt_tokens'] and 0 <= usage['completion_tokens']
        assert 0 <= (turn['reasoningTokens'] or 0) <= usage['completion_tokens']
    expected = expected_fields(task)
    fields = turn['normalizedFields']
    assert set(fields) <= set(expected)
    errors = sorted(k for k, v in expected.items() if fields.get(k) != digest(v))
    assert turn['extraFields'] >= 0 and turn['wrongFields'] == errors
    correct = not errors and not turn['extraFields']
    valid = bool(ep.get('model') and ep.get('provider') and usage.get('cost') == 0)
    if model != 'openrouter/free':
        valid = valid and ep['model'] == model and ep['provider'] == 'Nvidia'
    accepted = valid and correct and ep.get('http') == 200 and not turn['modelToolCalls']
    assert (turn['correct'], turn['modelOk'], turn['accepted']) == (correct, valid, accepted)
    assert turn['ok'] == (accepted and turn['returned'])
    if turn['ok']:
        assert ep.get('finish') == 'stop' and not ep.get('failure')
    if ep.get('finish')=='length':
        assert not turn['ok']


def summarize(task, measurements):
    arms = [sorted((x for x in measurements if x['i'] == i), key=lambda x: x['block']) for i in [0, 1]]
    assert all(len(x) == 10 for x in arms)
    first, second = [[t for x in seq for t in x['turns']] for seq in arms]
    assert len(first) == len(second) == 20
    delta = [1 - y['ms'] / x['ms'] for x, y in zip(first, second, strict=True)]
    passed = sum(x['ok'] and y['ok'] for x, y in zip(first, second, strict=True))
    # Each resampling unit comprises both temperatures on both installations.
    rng = random.Random(4373)
    draw = sorted(
        statistics.median([delta[2 * b + k] for b in rng.choices(range(10), k=10) for k in [0, 1]])
        for _ in range(50_000)
    )
    lo, hi = [percentile(draw, q) for q in [0.025, 0.975]]
    ratios = [percentile([t['ms'] for t in rows], .90) for rows in [first, second]]
    gain = statistics.median(delta)
    details = []
    for i, rows in enumerate((first, second)):
        part = arm(rows)
        part.update(version=VERSIONS[i], medianMs=median([t['ms'] for t in rows]), p90Ms=ratios[i],
                    setupMedianMs=median([r['setupMs'] for r in arms[i]]),
                    coldMs=median([t['ms'] for t in rows if t['heat'] == 'cold']),
                    warmMs=median([t['ms'] for t in rows if t['heat'] == 'warm']))
        details.append(part)
    return dict(task=task, model=MODELS[task], pairs=len(delta), validPairs=passed, arms=details,
                medianGain=round(gain*100, 4), interval=[round(x*100, 4) for x in (lo, hi)],
                deltaP90=round((ratios[1] / ratios[0] - 1)*100, 4),
                speedup=passed == 20 and gain >= .15 and lo > 0 and ratios[1] <= ratios[0] * 1.1)


def validate(data, kit, partial=False):
    assert __debug__ and data['version'] == VERSIONS[1]
    host_path = kit/'installation-1.0.11.json'
    assert sha(host_path)=='b55d6449cef2b3235b85d346c7edc379c1bdcb4f814e31b833a4cbedc7787594'
    host = load(host_path)
    reference = load(kit / 'evidence/live-pairs-110.json')
    portable = (kit/'inventory.json').is_file()
    root = kit if portable else kit/'kit'
    repo = kit if portable else kit.parents[1]
    inv = [sha(root / 'evidence/inventory-110.json'), sha(root / 'inventory.json')]
    assert inv == [host['previous'], host['inventory']]
    selected, witnessed, schemas, digests = {}, [], {}, set()
    auto = {}
    sampled = {}
    results = {}
    if not partial:
        assert set(data['series']) == set(MODELS)
    for recording in data['pilots'] + list(data['series'].values()):
        p = recording['pinned']
        task = p['case']
        cls = recording['classification']
        assert p['speed'] == p['tier'] == 'standard' and p['freeOnly']
        assert p['approval'] == 'never' and p['sandbox'] == 'readOnly'
        assert p['inputs'] == reference['series'][task]['pinned']['inputs']
        assert p['cli'] == host['cli'] and p['inventories'] == inv
        assert p['endpoint'].endswith(':free') or p['endpoint'] == 'openrouter/free'
        assert p['launcher'] == ('openrouter/openrouter-free' if p['endpoint'] == 'openrouter/free' else 'openrouter/'+p['endpoint'])
        assert p['maxTokens'] == (1100 if cls == 'limit1100' else 4608)
        if p['maxTokens'] == 4608:
            assert p['effort'] == 'medium'
        group = recording['observations']
        if cls != 'series':
            witnessed.append((task, cls))
            assert p['tag'] == 'pilot' and len(group) == 1
            b, = group
            assert b['block'] == -1 and b['i'] == 1 and b['version'] == VERSIONS[1] and b['engine'] == host['engine']
            t, = b['turns']
            assert t['question'] == QUESTIONS[task]
            if cls == 'timeout':
                assert b['failed']=='TimeoutError' and t['ms'] >= 146000 and 'endpoint' not in t
                assert t['check']['overlap'] > 0 and t['check']['pages'] == 6
                assert not t['ok']
                continue
            validate_response(task, t, p['endpoint'])
            if p['endpoint']=='openrouter/free':
                auto[task,t['raw']]=t['endpoint']['model']
            assert t['raw'] not in digests
            digests.add(t['raw'])
            assert b['ok'] == t['ok'] == (cls == 'main')
            if cls == 'main':
                assert t['endpoint']['model'] == MODELS[task] and t['endpoint']['provider'] == 'Nvidia'
                selected[task] = (p, t)
            elif cls == 'unavailable':
                assert t['endpoint']['http'] == 503 and not t['modelOk']
            else:
                assert t['endpoint']['finish'] == 'length' and t['reasoningTokens'] == p['maxTokens']
            continue
        assert task not in results and task in selected and data['series'][task] is recording
        pilot, basis = selected[task]
        assert p['tag'] == 'paired' and p['endpoint'] == MODELS[task]
        assert p.get('pilotResponse' if task == 'kns' else 'openrouterAutoPilot') == basis['raw']
        assert auto[task,p['openrouterAutoPilot']]==p['endpoint']
        for key in ['script', 'code', 'setup', 'template', 'transport', 'kompas', 'inputs', 'effort', 'maxTokens']:
            assert p.get(key) == pilot.get(key)
        if not partial:
            assert len(group) == 20
        rows = []
        for order, block in enumerate(group):
            idx, place = divmod(order,2)
            arm_id = (idx + place + (task == 'e7')) % 2
            assert (block['block'],block['place'],block['i']) == (idx,place,arm_id)
            assert (block['version'],block['engine']) == (VERSIONS[arm_id], ENGINES[arm_id])
            assert schemas.setdefault(arm_id,block['schema']) == block['schema']
            assert sampled.setdefault(('entry',arm_id),block['entry']) == block['entry']
            assert sampled.setdefault('profile',block['config']) == block['config']
            assert [r['heat'] for r in block['turns']] == ['cold','warm']
            assert block['ok'] == all(t['ok'] for t in block['turns'])
            assert block['timeMs']+1 >= block['setupMs']+sum(t['ms']for t in block['turns'])
            for t in block['turns']:
                validate_response(task,t,p['endpoint'])
                assert t['requests']==2 and t['endpoint']['http']==200
                assert t['endpoint']['model']==MODELS[task] and t['endpoint']['provider']=='Nvidia'
                assert t['endpoint']['usage']['cost']==0 and t['endpoint']['usage']['completion_tokens']<=p['maxTokens']
                assert t['endpoint']['fingerprint']==basis['endpoint']['fingerprint'] or pilot['endpoint']=='openrouter/free'
                assert t['raw'] not in digests
                digests.add(t['raw'])
                rows.append(t)
        if rows:
            assert len({t['endpoint']['fingerprint'] for t in rows}) == 1
        if not partial:
            results[task]=summarize(task,group)
    if not partial:
        assert witnessed == [('e7','limit1100'),('kns','limit1100'),('kns','timeout'),('kns','limit4608'),('e7','main'),('kns','unavailable'),('kns','timeout'),('kns','main')]
        assert len(digests)==86 and len(set(schemas.values()))==2 and sampled['entry',1]==sha(repo/'plugins/native-code-mode/server.mjs')
    return results


def faults(data):
    """Categorize the observed mismatches without reading local logs or exposing free text."""
    problems = {'length': 0, 'id_in_item': 0, 'collection_in_item': 0}
    for name, recording in data['series'].items():
        for b in recording['observations']:
            for t in b['turns']:
                if t['ok']:
                    continue
                if t['endpoint']['finish']=='length':
                    assert t['reasoningTokens']==recording['pinned']['maxTokens']
                    problems['length']+=1
                    continue
                assert name=='kns' and t['wrongFields']==['item']
                key={digest('api7-object-access'):'id_in_item',digest('Parts'):'collection_in_item'}[t['normalizedFields']['item']]
                problems[key]+=1
    return problems


def verify():
    folder = HERE.parent
    protocol = folder/'evidence/live-pairs-111.json'
    data=load(protocol)
    observed = validate(data, folder)
    prior = load(folder/'evidence/summary-live-pairs-111.json')
    assert prior['protocolSha256'] == sha(protocol) and prior['cases'] == observed
    assert prior['faults']==faults(data)
    arms = [row for result in observed.values() for row in result['arms']]
    assert prior['pilots']==len(data['pilots'])==8
    assert prior['measured']==sum(row['turns'] for row in arms)==80
    assert prior['networkRequests']==sum(row['answersOnModel'] for row in arms)==80
    assert prior['localToolCalls']==sum(row['realMcpCalls'] for row in arms)==600
    assert prior['correct']==sum(row['valid'] for row in arms)==70
    assert prior['tokens']==sum(row['tokens'] for row in arms)==148244
    assert sum(row['cost'] for row in arms)==0
    assert not any(case['speedup'] for case in observed.values())
    proof=load(folder/'evidence/sdk-direct-111.json')
    assert proof['expected']==expected_fields('kns')
    assert proof['checkedWith']==sha(HERE/'resolve_api7.mjs') and proof['test']==sha(HERE/'check_api7.mjs')
    assert proof['wireTextBytes']==11144 and proof['lines']==208 and proof['pageCount']==6
    assert prior['sdkReceipt']==sha(folder/'evidence/sdk-direct-111.json')
    print('Verified',sum(v['pairs'] for v in observed.values()),'pairs and',len(load(protocol)['pilots']),'pilot observations')


if __name__ == '__main__':
    verify()
