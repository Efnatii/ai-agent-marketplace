from pathlib import Path
import json,sys,hashlib,time,tomllib
root=Path(__file__).resolve().parents[1]
profile=root/'work/desktop-plugin/codex'
desktop=profile.parent
work=desktop/'Задания'
cli,bun=map(Path,sys.argv[1:3])
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def save(f,data):
    # Electron parses its JSON directly. A byte-order mark makes the client
    # discard the local onboarding state before any thread can be opened.
    encoding='utf-8' if f.name=='.codex-global-state.json' else 'utf-8-sig'
    f.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding=encoding)
assert __debug__ and not profile.exists()
profile.mkdir(parents=True)
save(profile/'.codex-global-state.json',{'electron-persisted-atom-state':{
    'electron:onboarding-projectless-completed':True,'last_completed_onboarding':int(time.time()*1000)},
    'electron-owner-atoms:signed-out':{'electron:onboarding-welcome-pending':False}})
work.mkdir()
(work/'контроль.txt').write_text('Щит №7\nДатчики 18\nРезультат 42\n','utf-8')
cfg=profile/'config.toml'
cfg.write_text('''model = "openrouter/openrouter-free"
model_provider = "fixture"
approval_policy = "never"
sandbox_mode = "read-only"
[windows]
sandbox = "mxc"
[features]
code_mode = true
code_mode_only = true
code_mode_tool_search = true
code_mode_only_strict_3p_tools = true
[model_providers.fixture]
name = "Локальный протокол приёмки"
base_url = "http://127.0.0.1:9/v1"
wire_api = "responses"
requires_openai_auth = false
request_max_retries = 0
stream_max_retries = 0
''',encoding='utf-8',newline='\n')
baseline=cfg.read_bytes()
sys.dont_write_bytecode=True
sys.path.insert(0,str(root))
import install
class Opt:
    node=pwsh=ps_resource_get=None
opt=Opt()
opt.bun=bun
def now():return time.monotonic_ns()
s=now()
status=install.install(opt,profile)
elapsed=(now()-s)//1000000
assert install.protected(tomllib.loads(cfg.read_text('utf-8')),profile)==tomllib.loads(baseline.decode('utf-8'))
assert not (profile/'auth.json').exists()
entry=Path(status['installed'])/'server.mjs'
save(desktop/'desktop-profile.json',dict(work=str(work),codexHome=str(profile),candidate=status['engine'],appExecutable=str(cli.parents[1]/'ChatGPT.exe'),
   cliExecutable=str(cli),provider='isolated_audit',archiveSHA256=status['sourceHash'],bridge=str(entry),entrySHA=sha(entry)))
baseline_path=desktop/'before.toml'
baseline_path.write_bytes(baseline)
receipt={k:v for k,v in status.items() if k!='installed'}
receipt.update(ms=elapsed,config_before=sha(baseline_path),config_after=sha(cfg),cli=sha(cli),protected=True)
save(root/'evidence/install-clean.json',receipt)
print(status['version'],status['verified'],elapsed)
