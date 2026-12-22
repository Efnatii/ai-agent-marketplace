from pathlib import Path
import sys,json,time
sys.dont_write_bytecode=True
from local_host import local_host,pack,short_id
def test(cli,profile):
    base=Path(__file__).resolve().parents[1]
    assert __debug__ and profile.is_relative_to(base/'work')
    project=profile.parent/'Задания'
    with local_host(cli,profile,project,base/'work'/('schema-'+short_id()+'.log'),
          ('features.multi_agent=true','model_reasoning_effort="medium"'))as(client,fixture):
        thread=client.start()['thread']['id']
        live=client.catalog(thread)
        names=[]
        original=fixture.reply
        def event(body):
            if not names:
                for t in body.get('tools',[]):
                    for op in [t,*t.get('tools',[])]:
                        if op.get('name')in ('spawn_agent','wait_agent','close_agent'):
                            args=op.get('parameters')or{}
                            names.append([t['name'],op['name'],list(args.get('properties',{})),args.get('required',[]),str(args.get('properties',{}).get('model',''))[:168]])
                print('Tools',[t.get('name')for t in body.get('tools',[])][:25])
            return original(body)
        fixture.reply=event
        output,items=client.turn(thread,['text(ALL_TOOLS.filter(t=>t.name.endsWith("__wait_agent")).map(t=>t.description.slice(-840)));'])
        print(str(output)[-927:])
        try:
            data=client.rpc('experimentalFeature/list',{'limit':200})
            print([[r.get('name'),r.get('enabled')] for r in data['data'] if 'agent'in r.get('name','') or 'collab'in r.get('name','')])
        except Exception as e:print(str(e)[:100])
        print('Schemas',names)
        for t in ['spawn_agent','collaboration.spawn_agent']:
            print(t,any(t in str(x)for x in names))
if __name__=='__main__':test(Path(sys.argv[1]),Path(sys.argv[2]).resolve())
