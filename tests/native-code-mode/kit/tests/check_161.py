"""Verify the release evidence offline. This does not drive a model or re-run the tests."""
from hashlib import sha256
from pathlib import PurePosixPath
import json
import re


def manifest(root):
    records = {}
    seen = {'sha256sums.txt'}
    for row in (root / 'SHA256SUMS.txt').read_text('utf8').splitlines():
        digest, name = row.split('  ', 1)
        rel = PurePosixPath(name)
        if (not re.fullmatch('[a-f0-9]{64}', digest) or not rel.parts or rel.is_absolute() or
                rel.as_posix() != name or '..' in rel.parts or ':' in name or '\\' in name or
                name.casefold() in seen or any(x.endswith((' ', '.')) for x in rel.parts)):
            raise ValueError('Некорректная запись описи')
        records[name] = digest
        seen.add(name.casefold())
    return records


def verify(root):
    if not __debug__:
        raise RuntimeError('Проверка требует включённых assert')
    expected = manifest(root)

    def digest(name):
        path = root / name
        assert name in expected and path.resolve().is_relative_to(root), name
        value = sha256(path.read_bytes()).hexdigest()
        assert value == expected[name], name
        return value

    def load(name):
        digest(name)
        return json.loads((root / name).read_bytes())

    def proof(name):
        return load('evidence/' + name + '.json')

    version = '1.0.61'
    plugin = 'plugins/native-code-mode/'
    index = load('inventory.json')
    assert {n for n in expected if n.startswith('plugins/')} == {n for n in index if n.startswith('plugins/')}
    assert all(digest(name) == val for name, val in index.items())
    for spec in ('plugin.json', '.codex-plugin/plugin.json'):
        assert load(plugin + spec)['version'] == version
    assert len([n for n in index if n.startswith(plugin+'skills/') and n.endswith('/SKILL.md')]) == 22
    install = proof('rules61-e2e')
    assert install['version'] == version and install['passed'] and install['rollback']
    assert install['inventory'] == digest('inventory.json') and install['instructions_received']
    assert not install['missing'] and not install['terminal'] and install['corrected'] == [10, 15, 21]
    assert any(s['version'] == '1.0.60' and s['action'] == 'verify' for s in install['steps'])
    assert all(s['unchanged'] for s in install['steps'])
    assert install['op_count'] == 47 and install['edits'] == 9
    prefix = plugin + 'native-releases/' + install['active'] + '/'
    engine = {k[len(prefix):]: v for k, v in index.items() if k.startswith(prefix)}
    assert engine and 'native-' + sha256(json.dumps(engine,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16] == install['active']
    suite = proof('suite-61')
    assert suite['inventory'] == install['inventory']
    cases = {case['name']:case['passed'] for case in suite['results']}
    for c in suite['results']:
        assert c['sha256'] == digest('tests/' + c['name'] + '.mjs')
    assert len(cases) == 21 and sum(cases.values()) == suite['passed'] >= 704
    on, off = proof('code-mode-on-61'), proof('code-mode-off-61')
    assert on['script'] == off['script'] == (root / prefix / 'flow.sha256').read_text().strip()
    assert on['rules_sha256'] == digest(plugin+'skills/native-execution/references/agents-fragment.md')
    assert set(p['id'] for p in on['phases']) == {'load','exchange','data','batch','checkpoint','control','resume','failure','files'}
    assert not any(p['terminal_calls'] for p in on['phases'])
    a = on['asserted_operations']
    jobs = proof('transport-61')
    cache = proof('json-61')
    reuse = proof('reuse-61')
    life = proof('lifecycle-61')
    wait = proof('wait-61')
    routing = proof('help-61')
    old = proof('help-before-61')
    fresh = proof('help-independent-61')
    operations = proof('operations-61')
    language = proof('languages-post61')
    cards = proof('cards-61')
    visual = proof('visual-61')
    browser = proof('stability-61')
    desktop = proof('wintab-61')
    widget = proof('widget-build-161')
    panel = proof('rules61-ui/report')
    assert widget['sha256'] == digest(prefix + widget['emitted'])
    assert browser['rel'] == panel['engine'] == install['active'] and browser['version'] == version
    assert len(panel['scenes']) == 14 and not panel['errors']
    for row in panel['scenes']:
        assert digest('evidence/rules61-ui/' + row['filename']) == row['sha256']
    assert widget['html'] == panel['raw'] == browser['sha256'] == visual['resource'] == cards['resource_sha256'] == desktop['widget']
    assert visual['review'] == desktop['offline_html']
    assert desktop['frames']['before32']['event'] == visual['scenes']['kept-31']['event']
    assert desktop['frames']['single61']['parent'] == visual['scenes']['single']['cell']
    assert desktop['frames']['pair61']['parent'] == desktop['frames']['pairFailed61']['parent']
    reviewed = []

    def point(n, success):
        assert n == len(reviewed) + 1 and success, 'Приёмка №' + str(n)
        reviewed.append(n)

    point(1, jobs['recoveries'] == 2 and jobs['parallel_probes'] == 4 and jobs['new_workers'] == 1
          and jobs['writes'] == 1 and not jobs['unconfirmed']['replayed'] and jobs['adjacent_values'] == [18,19])
    point(2, len(cache['pairs_ms']) == 20 and cache['stale'] == 0 and cache['revision_changed']
          and cache['reset_isolated'] and cache['same_size_mtime_changed'] and cache['hits'] == 20)
    point(3, cases['retention61'] >= 4 and cases['source-capacity'] >= 5)
    point(4, life['lost_ref_recovered'] and life['foreign_refused'] and life['wrong_version_refused'])
    point(5, a['rejected_invalid_batch'] == 30 and a['other_row_completed'])
    point(6, cases['flow61'] >= 9 and 'js' in on['tools'] and on['phases'][0]['calls'] == 2)
    point(7, len(old['ordinary']) == len(routing['ordinary']) == 24
          and sum(x['good'] for x in old['ordinary']) == 13
          and len(fresh['ordinary']) == 17 and len(fresh['negative']) == 11
          and all(x['good'] for group in (routing,fresh) for x in group['ordinary'] + group['negative']))
    point(8, wait['real_waits'] == [2,1] and wait['first_group_result_ms'] < 10000
          and wait['refused_unknown'] and wait['refused_mixed'] and wait['other_jobs_finished'])
    point(9, reuse['versions'] == 1 and reuse['unique_results'] == reuse['requested'] == 116
          and reuse['recovered_aliases'] == 3 and not reuse['foreign_execution'])
    inp = on['input_changes']
    point(10, life['conflict_rejected'] and life['prior_version_available'] and a['initial'] == 12
          and a['edited'] == 18 and inp['same_source'] and inp['values'] == [4,4.5])
    point(11, inp['checks'] == ['ok','application'] and inp['exit_code'] == 0 and inp['background_check'] is False
          and inp['group_completed'] == 2 and inp['group_invalid'] == 1
          and operations['validations'] == [['table.diff',True],['table.check',False]] * 4)
    point(12, operations['table_formats'] == ['rows','csv','json','xlsx'] and operations['duplicate_rows'] == [2,3]
          and operations['changed'] == 'K1' and operations['document_formats'] == ['txt','md','docx']
          and operations['query_sum'] == 42 and operations['routing'][:4] == ['table.diff','table.check','document.read',None])
    point(13, life['reset_value'] == 51 and a['cross_language'] == 'Щит 51' and a['stale_version_refused'])
    point(14, life['preserved_existing'] and life['invalid_destination_refused'] and life['export_executions'] == 0
          and life['execution_on_conflict'] == 1 and life['edit_result'] == life['file_result'] == 18)
    point(15, len(language['rows']) == 60 and all(x['passed'] for x in language['rows'])
          and a['file_results'] == [51,51,51,12] and operations['blender']['existing_interpreter']
          and not operations['created_environments'] and not operations['installations']
          and operations['mat_sum'] == 42 and operations['components'] == 2)
    c, r = (on['continuation'][k] for k in ('control','resume'))
    point(16, 'contextCompaction' in on['compaction']['items'] and c['value'] == r['value'] == 21
          and c['history_lookups'] == r['matched_checkpoint_reads'] == 1 and r['history_lookups'] == 0 and r['other_version_refused'])
    point(17, a['full_bytes'] == 83003 and a['tail_bytes'] == a['full_pages'] == 3)
    point(18, cards['events'] == 46 and cards['old_events'] == 32 and cards['deferred_restored'] == 4
          and not cards['duplicate_reopen'] and cards['media'] and cards['silent'] and cards['foreign_refused']
          and not visual['errors'] and len(visual['scenes']) == 8 and all(i['frame_count']==1 for i in visual['scenes'].values())
          and on['failure']['error_preserved'] and on['failure']['visible_resource'] and on['failure']['executions'] == 1
          and not browser['errors'] and browser['idle']['sizeChanges'] == 0 and len(browser['observations']) == 17)
    point(19, on['version'] == version and on['status'] == 'verified' and on['enabled'] and not off['enabled']
          and not off['tools'] and off['status'] == 'unavailable' and off['phases'][0]['calls'] == 0
          and all(not s['live_model'] and not s['model_network_requests'] for s in (on,off)))
    return reviewed
