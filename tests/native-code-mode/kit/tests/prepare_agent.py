from pathlib import Path
import sys
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base/'plugins/native-code-mode'))
from prepare import *
ap=argparse.ArgumentParser()
add_arguments(ap)
ap.add_argument('profile',type=Path)
ap.add_argument('workspace',type=Path)
a=ap.parse_args()
assert a.profile.resolve().is_relative_to(base/'work') and a.workspace.resolve().is_relative_to(base/'work')
d=prepare(a.profile,a)
for name,value in [('native-agent-profile.json','{"policy":"workspace-read-v1"}\n'),('config.toml','')]:
 f=a.profile/name
 if not f.exists():f.write_text(value,'utf-8')
 assert f.read_text('utf-8')==value
a.workspace.mkdir(parents=True,exist_ok=True)
for path,val in [(a.workspace/'контроль.txt','Сумма 42'),(a.workspace.parent/'сосед.txt','Отдельный проект')]:
 if not path.exists():path.write_text(val,'utf-8')
 assert path.read_text('utf-8')==val
print(d['versions'])
