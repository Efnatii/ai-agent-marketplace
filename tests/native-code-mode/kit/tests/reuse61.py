"""One real MCP connection, 116 varying arguments, explicit names and one role."""
import hashlib, json, sys
sys.dont_write_bytecode=True
from live61 import Host, accepted, raw_text, receipt

def check(home):
    with Host(home) as c:
        w=c.chat()
        code='''{
    const row = nativeValues.amount;
    const vat = (amount, percent) => Math.round(amount*percent/100);
    const bill = {net:row, vat:vat(row,20), total:row+vat(row,20)};
    nodeRepl.write(JSON.stringify(bill));
}'''
        cases=[]
        refs=set()
        for j in range(116):
            r=c.done(w,title='Начислить налог по строке',code=code,language='node',code_ref='invoice-'+str(j),inputs={'amount':(j+1)*100})
            s=accepted(r)
            refs.add(s['source_revision']['ref'])
            obj=json.loads(raw_text(r))
            assert obj==dict(net=(j+1)*100,vat=(j+1)*20,total=(j+1)*120)
            cases.append(obj)
        assert refs=={'invoice-0'},refs
        history=accepted(c.done(w,edit=dict(action='history',ref='invoice-37')))
        assert len(history['items'])==1 and history['retention']['used']==1
        for i in [0,37,115]:
            r=c.done(w,edit=dict(action='rerun',ref='invoice-'+str(i)),inputs=dict(amount=(i+1)*100))
            assert accepted(r)['source_revision']['ref']=='invoice-0' and json.loads(raw_text(r))==cases[i]
        foreign=c.chat()
        r=c.done(foreign,edit=dict(action='rerun',ref='invoice-0'),inputs=dict(amount=200))
        assert r['isError'] and r['structuredContent']['source_recovery']['reason']=='unknown',str(r)[:480]
        recovery=accepted(c.done(foreign,edit=dict(action='history',ref='invoice-0')))
        assert recovery['recovery']['reason']=='unknown' and not recovery['items']
        receipt('reuse-61',dict(requested=116,unique_results=len({r['total'] for r in cases}),versions=len(refs),
            recovered_aliases=3,foreign_execution=False,first=cases[0],last=cases[-1],
            digest=hashlib.sha256(json.dumps(cases,sort_keys=True).encode()).hexdigest()))
if __name__=='__main__':check(sys.argv[1])
