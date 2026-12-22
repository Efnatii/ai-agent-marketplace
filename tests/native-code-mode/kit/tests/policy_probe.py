"""Capture the public shape of the stock read-only test policy, no inherited env or IDs."""
import sys,json
for line in sys.stdin.buffer:
    packet=json.loads(line)
    if 'id' not in packet:continue
    verb=packet.get('method')
    if verb=='initialize':
        value=dict(protocolVersion=packet['params']['protocolVersion'],capabilities={'tools':{},'experimental':{'codex/sandbox-state':{},'codex/sandbox-state-meta':{}}},serverInfo={'name':'policy_probe','version':'1.0'})
    elif verb=='tools/list':
        value={'tools':[{'name':'shape','description':'Read the sandbox shape of this isolated offline test.','inputSchema':{'type':'object','properties':{}},'annotations':{'readOnlyHint':True}}]}
    elif verb=='tools/call' and packet['params']['name']=='shape':
        m=packet['params'].get('_meta',{})
        state=m.get('codex/sandbox-state') or m.get('codex/sandbox-state-meta') or {}
        result=dict(keys=sorted(m),launcherKeys=sorted(m.get('codex/sandbox-launcher',{})),stateKeys=sorted(state),
                   policy=state.get('permissionProfile'), fields={k:v for k,v in state.items() if isinstance(v,bool) or v is None or k=='codexLinuxSandboxExe' and isinstance(v,str) and not v},cwdFormat='url' if str(state.get('sandboxCwd')).startswith('file:') else 'path')
        value={'content':[{'type':'text','text':json.dumps(result,ensure_ascii=True)}]}
    else:value={}
    print(json.dumps(dict(id=packet['id'],jsonrpc='2.0',result=value)),flush=True)
