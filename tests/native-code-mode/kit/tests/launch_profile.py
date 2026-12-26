"""Перевод штатной команды между выпусками в пустом временном профиле."""
from pathlib import Path
import json,sys,tempfile,os
sys.dont_write_bytecode=True
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import install as i
def verify():
    if not __debug__:raise RuntimeError('Отключён контроль утверждений.')
    opt='--max-semi-space-size=8'
    env=os.environ.get('NODE_OPTIONS')
    with tempfile.TemporaryDirectory(prefix='native-profile-')as tmp:
        p=Path(tmp).resolve()
        def plugin(version,args):
            dest=p/'plugins/cache'/i.MARKET/i.NAME/version
            dest.mkdir(parents=True,exist_ok=True)
            (dest/'server.mjs').touch()
            (dest/'.mcp.json').write_text(json.dumps(dict(mcpServers=dict(native_js=dict(args=args)))),'utf8')
            return dest
        old=plugin('1.0.16',['./server.mjs'])
        new=plugin('1.0.17',[opt,'./server.mjs'])
        unknown=plugin('custom',['--trace-warnings','./server.mjs'])
        assert i.bridge_args(new)==[opt,str(new/'server.mjs')]
        assert i.bridge_args(old)==[str(old/'server.mjs')]
        def conf(args,enabled='true',home=p):
            return ('model = "keep"\r\n[mcp_servers."native_js"]\r\ncommand="node"\r\nenabled='+enabled+
                '\r\nargs = '+json.dumps(args,ensure_ascii=False)+'  # Локальный путь\r\n[mcp_servers.native_js.env]\r\nCODEX_HOME='+
                json.dumps(str(home))+'\r\n[features]\r\ncode_mode_only=true\r\n').encode()
        raw=conf(i.bridge_args(old))
        prior=i.config(raw)
        i.assert_known(prior,p)
        revised=i.adjust(raw,p,new)
        i.assert_known(i.config(revised),p)
        assert revised==conf(i.bridge_args(new))
        assert i.adjust(revised,p,new)==revised
        assert i.protected(i.config(revised),p)==i.protected(prior,p)
        assert i.reverse_adjust(revised,prior,p)==raw
        changed=revised+b'[mcp_servers.other]\r\ncommand="unchanged"\r\n'
        assert i.reverse_adjust(changed,prior,p)==raw+changed[len(revised):]
        assert i.adjust(b'[features]\ncode_mode=true\n',p,new)==b'[features]\ncode_mode=true\n'
        assert os.environ.get('NODE_OPTIONS')==env
        invalid=[conf([]),conf([opt]),conf([opt,str(old/'server.mjs')]),conf([opt,str(unknown/'server.mjs')]),
            conf(['--trace-warnings',str(new/'server.mjs')]),conf(['./server.mjs']),
            conf(i.bridge_args(new),'false'),conf(i.bridge_args(new),home=p/'other'),
            conf([opt,opt,str(new/'server.mjs')])]
        for item in invalid:
            try:i.assert_known(i.config(item),p)
            except ValueError:continue
            raise AssertionError('Сторонняя или отключённая команда принята за штатную')
        try:i.bridge_args(unknown)
        except ValueError:pass
        else:raise AssertionError('Посторонний аргумент из манифеста принят.')
        return {'rejected':len(invalid)+1,'roundTrip':True,'unrelatedEdits':True,'idempotent':True,'environment':True}
if __name__=='__main__':print(json.dumps(verify()))
