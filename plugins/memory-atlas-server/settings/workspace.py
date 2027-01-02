"""Срезы разрешённых каталогов. Содержимое и карта остаются в личном restic."""
from collections import defaultdict
import importlib.util
import json
import msvcrt
import os
from pathlib import Path, PureWindowsPath
import posixpath
import re
import stat
import subprocess
import sys
import tempfile
from urllib.parse import unquote

SPEC = importlib.util.spec_from_file_location('atlas_parts', Path(__file__).with_name('parts.py'))
parts = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(parts)
TIME_SPEC = importlib.util.spec_from_file_location('atlas_time', Path(__file__).with_name('snapshot_time.py'))
timeline = importlib.util.module_from_spec(TIME_SPEC)
TIME_SPEC.loader.exec_module(timeline)
choose, when = timeline.choose, timeline.when
HOME, STORE, STATE, KEY, LISTS = (Path(os.environ['ATLAS_' + k]).resolve()
                                  for k in ('RUNTIME', 'DESTINATION', 'WORK', 'PERSONAL_KEY', 'GROUPS'))
REPO = STORE / 'Снимки/Личные'
ID = re.compile('[0-9a-f]{64}')
NAME = re.compile(r'[а-яА-ЯёЁa-zA-Z0-9_-]{1,48}')


def check(ok, note):
    if not ok:
        raise ValueError(note)


def restic(*args, stdin=None):
    return subprocess.run([HOME / 'bin/restic.exe', '--no-cache', '-r', REPO, '--password-file', KEY, *args],
                          cwd=STATE, env={k: v for k, v in os.environ.items() if not k.upper().startswith('RESTIC_')},
                          input=stdin, stdout=subprocess.PIPE, check=True).stdout


def path_id(root):
    x = PureWindowsPath(root)
    check(re.fullmatch(r'[A-Za-z]:', x.drive) and x.is_absolute() and '..' not in x.parts,
          'Для среза нужен абсолютный путь на диске Windows')
    return '/' + x.drive[0].upper() + '/' + x.relative_to(x.anchor).as_posix()


def write(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.part', delete=False) as f:
        f.write(json.dumps(value, ensure_ascii=False, indent=2).encode('utf-8'))
    os.replace(f.name, path)


def approved(source):
    roots = []
    for name in source.read_text('utf-8-sig').splitlines():
        if not name.strip():
            continue
        path_id(name)
        root = Path(name)
        check(root.resolve(strict=True) == root and root != Path(root.anchor), 'Требуется конкретная папка или файл')
        for private in (STORE / 'Снимки', HOME / 'keys', HOME / 'Резерв', STATE, KEY, Path.home() / '.codex'):
            check(not root.is_relative_to(private) and not private.is_relative_to(root), 'Путь пересекает служебные данные')
        check(not any(root.is_relative_to(other) or other.is_relative_to(root) for other in roots),
              'Повторяющиеся или вложенные корни')
        roots.append(root)
    check(roots, 'Пустой список')
    return roots


def load_map(sid):
    check(ID.fullmatch(sid), 'Неверный снимок')
    options = json.loads(restic('snapshots', '--json', '--tag', 'atlas-map,source-' + sid))
    if not options:
        return None
    doc = json.loads(restic('dump', choose(options, 'latest')['id'], '/atlas.json'))
    check(doc['v'] == 1 and doc['snapshot'] == sid, 'Карта среза не совпала')
    return doc


def nodes(sid):
    result = {}
    for line in restic('ls', '--json', sid).splitlines():
        node = json.loads(line)
        if 'path' in node:
            check(node['type'] in ('file', 'dir'), 'В срезе есть ссылка или специальный объект')
            result[node['path']] = node
    return result


def restore_tree(sid, roots, layout, target, selected=None):
    found = {}
    for i, origin in enumerate(roots):
        key = path_id(origin)
        folder = target / f'{i + 1:02d}'
        slot = folder / PureWindowsPath(origin).name
        check(key in layout and slot.resolve().is_relative_to(target) and not folder.exists(),
              'Не найден корень среза или занято назначение')
        if layout[key]['type'] == 'file':
            if selected is None or key in selected:
                folder.mkdir()
                with slot.open('xb') as out:
                    subprocess.run([HOME / 'bin/restic.exe', '--no-cache', '-r', REPO, '--password-file', KEY,
                                    'dump', sid, key], stdout=out, cwd=STATE, check=True,
                                   env={k: v for k, v in os.environ.items() if not k.upper().startswith('RESTIC_')})
                found[key] = slot
            continue
        names = {k for k, v in layout.items() if v['type'] == 'file' and k.startswith(key + '/')}
        args = []
        if selected is not None:
            subset = names & selected
            if not subset:
                continue
            if subset != names:
                # Для имён с особыми символами безопаснее восстановить всё поддерево.
                paths = [n[len(key):] for n in sorted(subset)]
                if all(not re.search(r'[\[\]*?\\\r\n]', n) for n in paths):
                    patterns = target / f'{i}.txt'
                    patterns.write_text('\n'.join(paths) + '\n', 'utf-8')
                    args += ['--include-file', patterns]
            names = subset
        restic('restore', sid + ':' + key, '--verify', '--target', slot, *args)
        for name in names:
            found[name] = slot / name[len(key) + 1:]
    for name, file in found.items():
        check(file.resolve() == file and file.is_relative_to(target)
              and not file.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
              and file.stat().st_size == layout[name]['size'], 'Некорректный извлечённый файл')
    return found


def graph(files, roots):
    lut = {k.casefold(): k for k in files}
    edges, unresolved, duplicate = [], [], {}
    names = defaultdict(list)
    for path, data in sorted(files.items()):
        names[posixpath.basename(path).casefold()].append(path)
        if data['size']:
            first = duplicate.setdefault(data['sha256'], path)
            if first != path:
                edges.append(dict(source=path, target=first, kind='совпадение SHA-256'))
    for path, data in sorted(files.items()):
        for ref in data['refs']:
            raw = unquote(ref['target'].split('#')[0].split('?')[0]).replace('\\', '/')
            candidates = []
            if raw and not re.match('^[a-z]+:|^/', raw, re.I):
                for base in [posixpath.dirname(path), *roots]:
                    for suffix in ('', '.md', '.js', '.ts', '/index.js', '/__init__.py'):
                        full = posixpath.normpath(posixpath.join(base, raw + suffix)).casefold()
                        if full in lut:
                            candidates.append(lut[full])
                            break
                    if candidates:
                        break
            if len(candidates) == 1 and candidates[0] != path:
                edges.append(dict(source=path, target=candidates[0], at=ref['at'], kind=ref['kind']))
            else:
                unresolved.append(dict(source=path, at=ref['at'], reference=raw,
                                       candidates=names[posixpath.basename(raw).casefold()][:10]))
    return edges, unresolved


def compare(old, current):
    a, b = old['files'], current['files']
    deleted, added = set(a) - set(b), set(b) - set(a)
    changed = {n for n in set(a) & set(b) if a[n]['sha256'] != b[n]['sha256']}
    def grouped(doc, paths):
        by_digest = defaultdict(list)
        for path in sorted(paths):
            by_digest[doc[path]['sha256']].append(path)
        return by_digest
    gone, received = grouped(a, deleted), grouped(b, added)
    moves = [{'from': gone[h][0], 'to': received[h][0]} for h in sorted(gone.keys() & received.keys())
             if len(gone[h]) == len(received[h]) == 1]
    reverse = defaultdict(set)
    for doc in (old, current):
        for link in doc['links']:
            reverse[link['target']].add(link['source'])
    direct = deleted | added | changed
    queue = list(direct)
    affected = set()
    while queue:
        for peer in reverse[queue.pop()]:
            if peer not in affected and peer not in direct:
                affected.add(peer)
                queue.append(peer)
    def links(doc):
        return {(a['source'], a['target'], a['kind']) for a in doc['links']}
    return dict(previous=old.get('snapshot'), current=current['snapshot'], added=sorted(added),
                removed=sorted(deleted), moved=moves, changed=sorted(changed), affected=sorted(affected),
                linksAdded=sorted(links(current) - links(old)), linksRemoved=sorted(links(old) - links(current)))


def capture(label, group, source, listing):
    roots = approved(source)
    tags = [label, 'atlas-group-' + group]
    args = ['backup', '--json', '--skip-if-unchanged', '--force', '--group-by', 'paths,tags',
            '--tag', tags[0], '--tag', tags[1], '--files-from-verbatim', '-']
    response = restic(*args, stdin=('\n'.join(str(p) for p in roots) + '\n').encode('utf-8'))
    result = json.loads(response.splitlines()[-1])
    check(result['message_type'] == 'summary', 'Срез не создан')
    rows = json.loads(restic('snapshots', '--json', '--tag', ','.join(tags)))
    target = {str(p) for p in roots}
    matching = [s for s in rows if set(s['paths']) == target]
    current = choose(matching, result.get('snapshot_id') or 'latest')
    sid = current['id']
    existing = load_map(sid)
    if existing:
        write(listing, rows)
        return dict(snapshot=sid, files=len(existing['files']), analyzed=0, reused=len(existing['files']),
                    links=len(existing['links']), unchanged=True)
    prior = [s for s in matching if when(s) < when(current)]
    previous = load_map(choose(prior, 'latest')['id']) if prior else None
    layout = nodes(sid)
    files = {k for k, v in layout.items() if v['type'] == 'file'}
    reused = {}
    if previous:
        modified = {v['path'] for line in restic('diff', '--json', previous['snapshot'], sid).splitlines()
                    if 'path' in (v := json.loads(line))}
        reused = {k: row for k, row in previous['files'].items() if k in files - modified}
    data = dict(reused)
    # Имя может поменяться, а структура и разбор самого файла остаться теми же.
    # Относительные ссылки разрешаются заново уже по новой раскладке проекта.
    cache = {(row['sha256'], posixpath.splitext(path)[1].casefold()): row
             for path, row in (previous or {}).get('files', {}).items()}
    with tempfile.TemporaryDirectory(dir=STATE, prefix='atlas-project-') as tmp:
        for name, path in restore_tree(sid, current['paths'], layout, Path(tmp), files - set(reused)).items():
            checksum = parts.checksum(path)
            reuse_key = checksum, path.suffix.casefold()
            if reuse_key in cache:
                reused[name] = data[name] = cache[reuse_key]
            else:
                details = parts.inspect_file(path, path.suffix[1:].lower())
                data[name] = dict(size=path.stat().st_size, sha256=checksum, **details)
                cache[reuse_key] = data[name]
    check(set(data) == files, 'Опись неполна')
    edges, unresolved = graph(data, [path_id(p) for p in roots])
    manifest = dict(v=1, snapshot=sid, time=current['time'], scope=label, group=group, roots=current['paths'],
                    files=data, links=edges, unresolved=unresolved)
    if previous:
        manifest['delta'] = compare(previous, manifest)
    payload = json.dumps(manifest, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    restic('backup', '--json', '--stdin', '--stdin-filename', 'atlas.json', '--tag', 'atlas-map',
           '--tag', 'source-' + sid, stdin=payload)
    check(load_map(sid) == json.loads(payload), 'Обратное чтение карты не совпало')
    write(listing, rows)
    return dict(snapshot=sid, files=len(files), analyzed=len(data) - len(reused), reused=len(reused),
                links=len(edges), unresolved=len(unresolved), opaque=sum(r['status'] == 'opaque' for r in data.values()))


def main(action, label, group, sid, previous):
    check(label in ('project', 'collection') and NAME.fullmatch(group), 'Проверьте параметры среза')
    check(KEY.is_file() and (REPO / 'config').is_file(), 'Не готов личный репозиторий')
    suffix = '' if group == 'default' else '-' + group
    source = LISTS / (('Проект' if label == 'project' else 'Общее') + suffix + '.txt')
    listing = LISTS / (label + suffix + '-snapshots.json')
    if action == 'capture':
        check(sid == previous == 'latest', 'Для создания среза не требуется дата или номер')
        with (STATE / 'workspace.lock').open('a+b') as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            return capture(label, group, source, listing)
    rows = json.loads(restic('snapshots', '--json', '--tag', label + ',atlas-group-' + group))
    current = choose(rows, sid)
    doc = load_map(current['id'])
    check(doc and doc['group'] == group and doc['scope'] == label, 'Нужен снимок с полной картой')
    parent = STATE / 'Восстановлено'
    parent.mkdir(exist_ok=True)
    check(parent.resolve() == parent, 'Неизвестный каталог приёмки')
    target = Path(tempfile.mkdtemp(prefix=label + '-' + current['id'][:8] + '-', dir=parent))
    if action == 'restore':
        data = restore_tree(doc['snapshot'], doc['roots'], nodes(doc['snapshot']), target)
        check(set(data) == set(doc['files']) and all(parts.checksum(p) == doc['files'][k]['sha256']
              for k, p in data.items()), 'Несовпадение с картой среза')
        write(target / 'manifest.json', doc)
        return dict(snapshot=doc['snapshot'], verified=True, files=len(data), path=str(target))
    check(action == 'compare', 'Неизвестный режим')
    old = choose([s for s in rows if when(s) < when(current)], previous)
    base = load_map(old['id'])
    check(base, 'Нет карты начального среза')
    report = compare(base, doc)
    write(target / 'delta.json', report)
    return dict(path=str(target / 'delta.json'), **{k: len(v) if isinstance(v, list) else v for k, v in report.items()})


if __name__ == '__main__':
    print(json.dumps(main(*sys.argv[1:]), ensure_ascii=False))
