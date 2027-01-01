const initial=await f.native({
    title:'Сохранить исходник расчёта комплектов',
    code_ref:'stock61',language:'python',mode:'isolated',args:['6'],
    code:'import sys\nprint(int(sys.argv[1])*2)',save_source:'parts.py'
});
assure(asText(initial).trim()==='12','initial');
const changed=await f.edit(initial,[{start:2,end:2,expected:'print(int(sys.argv[1])*2)',text:'print(int(sys.argv[1])*3)'}],{
    title:'Поменять норму на один комплект',args:['6']
});
assure(asText(changed).trim()==='18','edit');
const resume=f.handoff('stock-demo',kit61.version);
await resume.save({language:'python',ref:f.ref(changed),next:'rerun'});
text(['ACCEPT61','saved',asText(changed).trim()]);
