"""Verify two different extension lifecycles on an actual isolated marketplace installation."""
from pathlib import Path
import sys, re, hashlib
sys.dont_write_bytecode = True
base = Path.cwd() / 'Native-Code-Mode'
if Path(globals().get('__file__', '')).name == 'extension-153.py':
    base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / 'tests'))
from harness129 import Audit as Common, check, root, load, digest, install, MODEL, pack
from libraries129 import details, find, add
import extensions129, bun_plugin129 as bun


class Audit(Common):
    def __init__(self, label, name):
        assert __debug__ and re.fullmatch('(accept|ready|remote|clean|stable)153', label)
        assert re.fullmatch('[a-z0-9-]+', name)
        self.folder = root / 'work' / ('mp-' + label)
        self.work = self.folder / 'Задания'
        self.home = self.folder / 'codex'
        self.packs = self.home / 'packages/native'
        version = load(root / 'plugins/native-code-mode/plugin.json')['version']
        proof = load(root / 'evidence' / ('marketplace-' + label + '.json'))
        assert proof['accepted'] and proof['unchanged'] and proof['version'] == version == '1.0.53'
        self.installed = self.home / 'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode' / version
        for p in (self.home, self.work, self.packs, self.installed):
            assert p.resolve(strict=True) == p and p.is_relative_to(root / 'work')
        assert not (self.home / 'auth.json').exists()
        self.cli = install.prepare.resolve_tools() / 'codex.exe'
        self.config = self.home / 'config.toml'
        self.before = digest(self.config)
        self.attempt = self.folder / name
        self.attempt.mkdir()
        self.trace = self.attempt / 'progress.json'
        self.log = dict(version=version, inventory=digest(root / 'inventory.json'),
                        cli=digest(self.cli), harness=digest(root / 'tests/harness129.py'),
                        fixture=digest(root / 'tests/local_host.py'), inference=False,
                        endpoint='loopback', speed='standard', model=MODEL,
                        connections=[], rows=[], calls=0, shell=0)
        self.validate()


def build(label, tag):
    a = Audit(label, tag)
    name = 'native-parts-' + hashlib.sha256(tag.encode()).hexdigest()[:10]
    dep = 'nativereuse' + label
    before = a.packs / 'bun/node_modules' / dep / 'index.js'
    assert before.read_text('utf8') == 'export const compute = n => 7 * n;\n'
    keep = digest(before)
    file = bun.make_mod(a, name)
    a.log.update(module=digest(bun.__file__), extension=name, distribution=digest(file))
    dest = a.packs / 'bun/node_modules' / name
    assert not dest.exists()
    sample = a.work / (name + '.ts')
    with sample.open('x', encoding='utf-8') as f:
        f.write('export {default} from "native-bom:3+8";\n')

    def ts(title, source):
        row, = a.run(title, [details('bun', source, title)])
        return row['value']

    plan = 'const buildParts=async (plugins:any[])=>Bun.build({entrypoints:[' + pack(str(sample)) + '],target:"bun",throw:false,plugins});'
    off = 'console.log(String((await buildParts([])).success))'
    with a.open(write=True):
        found, manager = find(a, {'bun': name})
        a.expect('absent', {'bun': None}, found)
        a.expect('disabled-before', 'false', ts('Проверить формат ведомости до установки', plan + off))
        added = add(a, manager, 'bun', file, 'Добавить проверенный модуль сборки ведомостей')
        a.expect('install', 0, added['exit'])
        a.expect('discover', {'bun': '1.0.0'}, find(a, {'bun': name})[0])
    entry = dest / 'index.mjs'
    a.expect('source', hashlib.sha256(bun.plugin.encode()).hexdigest(), digest(entry))
    for n in (1, 3):
        with a.open(write=True):
            actual = ts('Определить путь подключённого обработчика',
                        plan + 'const {parts,origin}=await import("' + name + '");console.log(origin)')
            a.expect('path-' + str(n), True, Path(actual).resolve() == entry.resolve() == entry)
            built = ts('Посчитать изделия в ведомости через Bun.build', '''
const handler = parts(''' + str(n) + ''');
const bundle = await buildParts([handler.plugin]);
const body = bundle.success ? await bundle.outputs[0].text() : "";
const count = body.match(/COUNT_FROM_EXTENSION_([0-9]+)/);
console.log([bundle.success, handler.count(), count?.[1] ?? "-"].join("/"))
''')
            a.expect('build-' + str(n), 'true/1/' + str(11 * n), built)
            a.expect('disabled-' + str(n), 'false', ts('Собрать ту же ведомость без обработчика', off))
            a.expect('prior-' + str(n), '56', ts('Сверить прежний модуль после установки',
                      'console.log((await import("' + dep + '")).compute(8))'))
    a.expect('unchanged', keep, digest(before))
    a.finish()


if __name__ == '__main__':
    label, which, tag = sys.argv[1:]
    if which == 'powershell':
        extensions129.Audit = Audit
        extensions129.exercise(label, tag)
    else:
        assert which == 'bun'
        build(label, tag)
