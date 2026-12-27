"""Rebuild the exact public tool-selection inputs without contacting a provider.

The original model completions were untrusted. The evidence records response hashes
and decisions. Verifying a request cannot reproduce the model's random choice.
"""
from pathlib import Path
import json,hashlib,re,sys
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from snapshot125 import previous,resolve
from route_choice_123 import pack
def need(cond,tag):
    if not cond:raise ValueError(tag)
def digest(x):return hashlib.sha256(x).hexdigest()
def slim(value):
    if type(value)==list:return list(map(slim,value))
    if type(value)==dict:return {k:slim(v)for k,v in value.items()if k!='description'}
    return value
def choices(root):
    file='plugins/native-code-mode/skills/native-execution/SKILL.md'
    prior=previous(root)
    first=resolve(file,prior[file],root)
    read=lambda s:json.loads((root/'evidence'/s).read_bytes())
    record=read('tool-choice-126.json')
    need(record['inventory']==digest((root/'inventory.json').read_bytes()),'Inventory')
    need(set(record['series'])=={'prior','current','additional'},'Missing model sample')
    def fn(name,description,arg):
        return dict(name=name,description=description,parameters={'type':'object','properties':{arg:{'type':'string'}},'required':[arg],'additionalProperties':False})
    term=fn('exec_command','Run a command in the current PowerShell terminal. Supports command-line programs and scripts.','cmd')
    patch=fn('apply_patch','Edit an existing project file with a direct textual patch. Use the Begin Patch, Update File, @@ and End Patch syntax.','patch')
    old=read('interface-125.json');new=read('interface-126.json')
    need(slim(old)==slim(new)and len(new['parameters']['properties'])==35,'Input schema')
    need(old['name']==new['name']=='mcp__native_js__js','Public tool name')
    fields={key for key,v in new['parameters']['properties'].items()if v!=old['parameters']['properties'][key]}
    need(fields=={'args','script_path','language','code','source_type'},'Only five field descriptions should change')
    seen=set()
    for mode,rule,tool,lang,total,precise in [('prior',first,old,'same',3,1),('current',root/file,new,'same',5,4),('additional',root/file,new,'additional',6,6)]:
        data=record['input'][lang];samples=record['series'][mode]
        need(len(data)==len(samples)==6 and len({x[0]for x in data})==6,mode)
        body=rule.read_text('utf-8-sig').split('---',2)[2].strip()
        need(len(body.encode())==(6622 if mode=='prior' else 6439),'Skill body')
        for i,((name,question,expected),r)in enumerate(zip(data,samples,strict=True)):
            msg=question+('\n'+expected['code']if expected and 'code'in expected else '')
            tools=[term,tool,patch]if i%2==0 else[tool,term,patch]
            payload={'model':'openrouter/free','service_tier':'default','stream':False,'store':False,
                     'messages':[{'role':'system','content':body},{'role':'user','content':msg}],
                     'tools':[dict(type='function',function=x)for x in tools],'tool_choice':'auto',
                     'max_tokens':3000,'reasoning':{'effort':'none','exclude':True}}
            need(r['case']==name and r['schema']==digest(pack(tool).encode())and r['skill']==digest(rule.read_bytes()),name)
            need(r['sent']==digest(pack(payload).encode())and r['order']==[t['name']for t in tools],name)
            need(r['version']==('1.0.25'if mode=='prior'else'1.0.26')and r['tier']=='default'and r['wire']=='openrouter/free'
                 and r['client']=='openrouter/openrouter-free'and r['backend'].endswith(':free')and r['http']==200,name)
            need(r['synthetic']and not r['modelCodeExecuted'] and r['usage']['cost']==0,name)
            need(r['sent']not in seen and re.fullmatch(r'[0-9a-f]{64}',r['hash']),name)
            seen.add(r['sent'])
            if r['exact']:need(r['route']and r['calls']==1 and r['selected']==tool['name'] and r['title'],name)
        need(sum(x['route']for x in samples)==total and sum(x['exact']for x in samples)==precise,mode)
    need(record['series']['current'][1]['calls']==0 and not record['series']['current'][5]['exact'],'Unresolved choices')
    items=record['validated']
    need(items['inventory']==record['inventory']and items['configUnchanged']and items['shellCalls']==0 and items['completedChecks']
         and not items['liveInferenceInReplay']and not items['allProposalsSucceeded'],'Local replay')
    need(len({x['case'] for x in items['tested']})==8 and len(items['tested'])==8 and items['retained']==['21','42'],'Sessions')
    policy=record['readOnlyPowerShell']
    need(policy['sandbox']=='readOnly'and policy['found']and policy['cmdletBefore']==policy['cmdletAfter']=='42'
         and policy['exits']==[1,1]and policy['error']=='SecurityException','Policy')
    need(items['executionFailures']==[{'case':'JS session','reason':'process is not defined'},
            {'case':'PowerShell file','reason':'Execution policy lookup denied','control':policy['receipt']}],'Preserve refusals')
    return len(seen)
if __name__=='__main__':
    print('Проверено запросов',choices(Path(__file__).resolve().parents[1]))
