from pathlib import Path
import sys
sys.dont_write_bytecode=True
from local_host import local_host,pack,short_id
cli,profile,dest=map(Path,sys.argv[1:])
work=profile.parent/'Задания'
tool=Path(__file__).with_name('policy_probe.py')
options=('mcp_servers.policy_probe.command='+pack(sys.executable),'mcp_servers.policy_probe.args='+pack(['-I','-B',str(tool)]))
with local_host(cli,profile,work,dest/('shape-'+short_id()+'.log'),options) as (app,fixture):
    thread=app.start()
    app.catalog(thread['thread']['id'])
    answers,ops=app.turn(thread['thread']['id'],['text((await tools.mcp__policy_probe__shape({})).content[0].text)'])
    print(pack(answers)[:1400])
