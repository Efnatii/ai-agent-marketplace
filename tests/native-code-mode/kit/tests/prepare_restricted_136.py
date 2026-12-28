"""A setup/upgrade from a restricted caller must work without inheriting ProgramFiles."""
from pathlib import Path
from unittest.mock import patch
import os,sys,json,importlib.util
def probe(plugin=None):
    assert __debug__ and os.name=='nt'
    src=Path(plugin) if plugin else Path(__file__).resolve().parents[1]/'plugins/native-code-mode'
    spec=importlib.util.spec_from_file_location('candidate_setup',src/'prepare.py')
    target=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(target)
    app=target.resolve_tools()
    with patch.dict(os.environ):
        os.environ.pop('ProgramFiles',None)
        # Both a known good pair and a missing single member must leave
        # registration alone. These are ordinary fixture files, never run.
        manifest=dict(schemaVersion=1,psInstaller=str(src/'server.mjs'),psResourceGet=str(src/'plugin.json'))
        assert target.registered_powershell(manifest) is None
        assert target.registered_powershell(dict(manifest,psInstaller=str(src/'absent.exe'))) is None
        assert target.registered_powershell(dict(manifest,psResourceGet=str(src/'absent.psd1'))) is None
        root=target.program_files()
        assert root and root.is_absolute()and root.is_dir()
        os.environ['ProgramFiles']='relative'
        assert target.program_files()==root
        with patch('winreg.OpenKey',side_effect=PermissionError('restricted')):
            assert target.program_files() is None
            assert target.registered_powershell(dict(schemaVersion=1,psInstaller='unknown',psResourceGet='another')) is None
            # Do not synthesize any directory when the registered location is unavailable.
            with patch.object(target,'which_file',return_value=None),patch.object(target,'ps_query',return_value=''):
                try:target.ps7(None)
                except RuntimeError as ex:assert 'PowerShell 7'in str(ex)
                else:raise AssertionError('Unexpected interpreter')
        os.environ['ProgramFiles']=str(root)
        assert target.program_files()==root
        assert target.ps7(None,str(app/'codex.exe'))==(app/'codex.exe').resolve()
    return dict(kept=True,missingPair=True,partial=True,absolute=True,relativeIgnored=True,refusal=True,repairScope=True,unregistered=True,configured=True,explicit=True)
if __name__=='__main__':print(json.dumps(probe(*sys.argv[1:])))
