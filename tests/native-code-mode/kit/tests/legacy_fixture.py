from pathlib import Path
import sys,os,subprocess,tomllib,json,shutil
sys.dont_write_bytecode=True
from cli_registration import env_for
base=Path(__file__).resolve().parents[1]
cli,profile=map(Path,sys.argv[1:])
assert profile.resolve()==base/'work/Чистая установка/Профиль'
source=profile/'config.toml'
cfg=tomllib.loads(source.read_text('utf-8-sig'))
assert cfg['plugins']=={'native-code-mode@native-local':{'enabled':True}}
assert cfg['marketplaces']['native-local']['source'].endswith(str(base))
assert not (profile/'auth.json').exists()
for op in [['plugin','remove','native-code-mode@native-local','--json'],['plugin','marketplace','remove','native-local']]:
 r=subprocess.run([cli,*op],env=env_for(profile),capture_output=True,timeout=60,cwd=profile.parent/'Задания')
 if r.returncode:raise ValueError(r.stderr[:250])
assert not {k:v for k,v in tomllib.loads(source.read_text('utf-8-sig')).items() if v}
target=profile/'code-mode/native-repl-bridge.mjs'
source_plugin=base/'plugins/native-code-mode'
if not target.is_file():shutil.copyfile(source_plugin/'server.mjs',target)
release=source_plugin/'native-releases'
if not (profile/'code-mode/native-releases').is_dir():
    shutil.copytree(release,profile/'code-mode/native-releases')
runtime=json.loads((profile/'packages/native/runtimes.json').read_text('utf-8-sig'))
text='''# Неприкосновенные параметры испытания
model = "openrouter/openrouter-free"
approval_policy = "never"
sandbox_mode = "read-only"
[windows]
sandbox = "mxc"
[features]
code_mode = true
code_mode_only = true
[skills]
max_context_tokens = 8500
[[skills.config]]
name = "test-untouched"
enabled = false
[mcp_servers.control]
enabled = false
command = "outside-native"
[mcp_servers.native_js]
args = ['''+json.dumps(str(target),ensure_ascii=False)+'''] # сохранить комментарий
command = '''+json.dumps(runtime['node'])+'''
enabled = true
supports_parallel_tool_calls = true
startup_timeout_sec = 120
[mcp_servers.native_js.env]
CODEX_HOME = '''+json.dumps(str(profile),ensure_ascii=False)+'''\n'''
source.write_bytes(text.replace('\n','\r\n').encode('utf-8'))
(profile.parent/'legacy-baseline.toml').write_bytes(source.read_bytes())
print('Рабочий имитатор прежнего MCP, прежний навык и две независимые настройки готовы.')
