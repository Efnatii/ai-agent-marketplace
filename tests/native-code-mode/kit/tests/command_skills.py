"""Verify the actual Codex skills/list result without creating threads or changing user settings."""
import sys
sys.dont_write_bytecode=True
from installed_server import Live,install,root,Path,hash_obj
import hashlib,json,re,os
def is_current_catalog(label,current):
    return label in {prefix+current for prefix in ('local','remote','field','clean','ship','ready','accept','stable','done')}
def is_catalog_session(label):
    version=install.load(root/'plugins/native-code-mode/plugin.json')['version']
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',version):return False
    major,minor,patch=version.split('.')
    current=major+(minor if minor!='0' else '')+patch
    return is_current_catalog(label,current) or label in (
        'local121','remote121','local122','remote122','local123','remote123',
        'final123','ready123','local124','remote124','local125','remote125')
def verify(profile,work,origin="native-local"):
    import yaml
    component='plugins/native-code-mode'
    folder=root/component/'skills'
    installed=profile/'plugins/cache'/origin/'native-code-mode'/install.load(root/component/'plugin.json')['version']
    expected={s.name:s for s in folder.iterdir()if (s/'SKILL.md').is_file()}
    implicit={'native-'+name for name in 'execution find compare query read env edit recipe jobs index'.split()}
    assert set(expected)=={'native-'+name for name in 'execution edit env find install jobs link mod read settings compare cost doctor export index optimize profile query recipe resume test trace'.split()}
    cfg=install.read(profile/'config.toml')
    cli=install.prepare.resolve_tools()/'codex.exe'
    instance=Live(cli,profile,work)
    data=[]
    try:
        version=instance.init()
        result=instance.rpc('skills/list',dict(cwds=[str(work)],forceReload=True),timeout=55)['data']
        for entry in result:
            for item in entry['skills']:
                key=item['name'].split(':')[-1]
                if key not in expected or not item.get('enabled'):continue
                src=expected[key]
                fields=yaml.safe_load((src/'agents/openai.yaml').read_bytes())
                meta=fields['interface']
                declared=yaml.safe_load((src/'SKILL.md').read_text('utf-8').split('---',2)[1])
                on_disk=Path(item['path']).resolve()
                assert on_disk==installed/'skills'/key/'SKILL.md', (on_disk,key)
                assert install.digest(on_disk)==install.digest(src/'SKILL.md')
                assert install.digest(on_disk.parent/'agents/openai.yaml')==install.digest(src/'agents/openai.yaml')
                assert item['description'].strip()==declared['description'].strip()
                assert re.search('[А-Яа-яЁё]',meta['display_name']) and '$'+key in meta['default_prompt']
                visible=item.get('interface')or {}
                policy=item.get('policy')or {}
                assert visible.get('displayName')==meta['display_name'] and visible.get('shortDescription')==meta['short_description'], visible
                if key!='native-execution':
                    assert fields['policy']['allow_implicit_invocation'] is (key in implicit),key
                    if 'allowImplicitInvocation' in policy:assert policy['allowImplicitInvocation'] is (key in implicit),key
                for target in re.findall(r'\]\(([^)]+)\)',(src/'SKILL.md').read_text('utf8')):
                    if '://' not in target:
                        dest=(on_disk.parent/target.split('#')[0]).resolve()
                        assert dest.is_relative_to(installed) and dest.is_file(),target
                data.append(dict(registered=item['name'],title=meta['display_name'],command='$'+key,hash=install.digest(on_disk),
                    policy=policy,exclusive=key not in implicit))
        assert len(data)==len(expected) and {i['command'][1:]for i in data}==set(expected),data
    finally:
        instance.close()
        assert cfg==install.read(profile/'config.toml')
    return dict(inventory=install.digest(root/'inventory.json'),app=version['userAgent'].split(' ')[0][:95],
                commands=data,unchanged=True,modelRequests=0)
if __name__=='__main__':
    assert __debug__
    mode=sys.argv[1]
    assert mode in ('demo','working') or is_catalog_session(mode)
    origin='native-local' if mode in ('demo','working') else 'efnatii-ai-agent-marketplace'
    desk=root/'work'/('desktop-121' if mode=='demo' else 'mp-'+mode)
    test=Path(os.environ.get('CODEX_HOME')or Path.home()/'.codex') if mode=='working' else desk/'codex'
    out=Path(sys.argv[2]); assert not out.exists() and (test/'config.toml').is_file()
    result=verify(test,root if mode=='working'else desk/'Задания',origin)
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf8')
    print(result['app'])
    for s in result['commands']:print(s['registered'],s['title'],s['policy'])
