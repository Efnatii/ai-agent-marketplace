"""Inject a failed registry switch only in the anonymous profile of upgrade_chain.py."""
from pathlib import Path
from contextlib import ExitStack
from tempfile import TemporaryDirectory
import os, sys, json, time

if sys.version_info < (3, 11) or not __debug__ or os.name != 'nt':
    raise SystemExit('Нужны Windows и Python 3.11+ без -O')
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from upgrade_chain import load, sha, verify_files


def main(kit, trial):
    assert trial.name.startswith('installer-triple-')
    previous = load(trial / 'history.json')
    assert previous['ok'] and len(previous['steps']) == 7
    assert previous['steps'][-1]['installer'] == sha(kit / 'install.py')
    assert previous['inventories'][-1] == sha(kit / 'inventory.json')
    home = trial / 'codex'
    assert home.resolve() == home and not (home / 'auth.json').exists()
    assert home != Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex').resolve()
    if 'home' in previous:
        assert sha(home / 'installation_id') == previous['home']
    sys.path.insert(0, str(kit))
    import install as module
    assert module.ROOT == kit
    cfg = home / 'config.toml'
    marker = module.owner(home) / 'current.json'
    assert load(marker)['version'] == '1.0.11'
    checkpoint = cfg.read_bytes(), marker.read_bytes()
    assert module.protected(module.config(checkpoint[0]),home).keys() <= {'features','check_for_update_on_startup'}
    released = {}
    for directory, source, _ in module.registered_caches(home):
        released[directory] = load(source/'inventory.json')
    expected = {'1.0.9':77, '1.0.10':83, '1.0.11':85}
    def snapshot():
        return {k.name: verify_files(k, v) for k, v in released.items()}
    assert snapshot() == expected
    with TemporaryDirectory(dir=trial) as place:
        folder = Path(place).resolve()
        file = folder/'bound'
        moved = folder/'freed'
        file.write_bytes(b'file-handle-test')
        with ExitStack() as handles:
            for i in range(660):
                module.pin_sources(handles,file)
            try:
                file.rename(moved)
            except PermissionError:
                pass
            else:
                raise AssertionError('Файл можно переместить во время обновления')
        file.rename(moved)
        assert moved.read_bytes() == b'file-handle-test'
    invoke = module.call
    stages = []
    class InjectedFailure(Exception):
        pass
    def interrupt(cli, profile, *args, **options):
        assert profile == home
        assert args[:2] == ('plugin','marketplace')
        if args[2] == 'remove':
            value = invoke(cli,profile,*args,**options)
            assert module.previous_source(module.config(cfg.read_bytes())) is None
            stages.append('removed')
            return value
        assert args[2] == 'add' and stages == ['removed']
        stages.append('failed before add')
        raise InjectedFailure('Отказ в ходе смены источника')
    try:
        module.call = interrupt
        try:
            module.rollback(home)
        except InjectedFailure:
            pass
        else:
            raise AssertionError('Отказ не обнаружен')
    finally:
        module.call = invoke
    assert stages == ['removed','failed before add']
    assert checkpoint == (cfg.read_bytes(), marker.read_bytes())
    assert snapshot() == expected
    verified = module.verify_requested(home)
    assert verified['version'] == '1.0.11'
    receipt = dict(installer=sha(kit/'install.py'), handles=660, stages=stages,
                   profileRestored=True,markerRestored=True,versions=expected,
                   cli=verified['version'],ok=True)
    with (trial/('interrupted-'+str(time.time_ns())+'.json')).open('xb') as target:
        target.write((json.dumps(receipt,indent=2)+'\n').encode())
    print(json.dumps(receipt))


if __name__ == '__main__':
    main(*(Path(arg).resolve(strict=True) for arg in sys.argv[1:]))
