// Keep exactly the same strings as the runtime for numbered errors and source diffs.
import assert from 'node:assert/strict';
export async function checkLines({show,q,report,snap,fixturesByKind,theme,width}){
  let rank=600;
  async function card(k,kind,data){
    const next=structuredClone(fixturesByKind[kind]);
    if(data)next.result._meta['native-execution/workbench'].view.data=data;
    fixturesByKind[k]=next;await show(k,rank++);
    assert.equal(await q('.lab-result').count(),1);
    const geometry=await q('.lab-result').evaluate(el=>({excess:el.scrollWidth-el.clientWidth,
      height:el.clientHeight,failed:el.hasAttribute('data-failed')}));
    assert.ok(geometry.excess<=1);
    assert.equal(geometry.failed,kind==='error');
    report.results.push({k,width,theme,...geometry});
  }
  const source=fixturesByKind.error.result._meta['native-execution/workbench'].view.data;
  const cases=[
    ['python',source,/from|import/],
    ['node',{language:'node',code:'const qty = 17;\r\nthrow new Error("Цена <b>нет</b>");',line:2,error:'Ошибка проверки'},/const|throw/],
    ['ts',{language:'typescript',code:'const rate: number = 17;\nconst fee: number = null;',line:2,message:'Тип значения'},/const|number/],
    ['ps',{language:'powershell',code:"$x = 42\r\nWrite-Output $x\r\nthrow 'Проверка'",line:3,message:'Остановка'},/throw|Write-Output|\$x/i],
    ['sql',{language:'sql',code:'SELECT SUM(amount)\nFROM missing_table;',line:2,message:'Источник отсутствует'},/SELECT|FROM/i]
  ];
  for(const [name,data,pattern]of cases){
    await card('fault-'+name,'error',name==='python'?null:data);
    const hits=await q('.lab-error [class*="hljs-"]').allTextContents();
    assert(hits.some(v=>pattern.test(v)),name+': no matching tokens, '+JSON.stringify(hits).slice(0,240));
    assert.equal(await q('.lab-error b').count(),0);
    const text=await q('.lab-error code').evaluateAll(els=>els.map(el=>{
      const line=el.cloneNode(true);line.querySelector('.lab-line-number')?.remove();return line.textContent
    }));
    assert.deepEqual(text,data.code.split(/\r?\n/));
    assert.equal(await q('.lab-error .lab-remove').count(),1);
    assert.equal(Number(await q('.lab-error .lab-remove .lab-line-number').textContent()),data.line);
    report.results.at(-1).tokens=hits.length;
    if(name==='python'||name==='node')await snap('line-'+name)
  }
  await card('line-window','error',{language:'python',code:Array.from({length:80},(_,i)=>'x = '+i).join('\n'),line:30,message:'Ссылка на строку'});
  assert.deepEqual((await q('.lab-error .lab-line-number').allTextContents()).map(Number),[27,28,29,30,31,32,33]);
  await card('line-unknown','error',{language:'text',code:'1\n2\n3',line:12,message:' ',error:'Неверная позиция'});
  assert.equal(await q('.lab-error .lab-remove').count(),0);
  assert.equal(await q('.lab-error .lab-alert').textContent(),'Неверная позиция');
  assert.equal(await q('.lab-error .lab-note').count(),1);
  assert.equal(await q('.lab-error [class*="hljs-"]').count(),0);
  await card('line-empty','error',{code:'',message:'',line:1});
  assert.equal(await q('.lab-error code').count(),0);
  assert.ok((await q('.lab-error .lab-alert').textContent()).trim());
  await card('line-diff','diff',{language:'python',before:'qty = 17\r\nprice = 83\r\nprint(qty * price)',after:'qty = 17\r\nprice = 89\r\nprint(qty * price)'});
  for(const [type,value]of [['remove','83'],['add','89']]){
    assert.equal(await q('.lab-'+type+' .hljs-number').textContent({timeout:2500}),value);
    assert.equal((await q('.lab-'+type).textContent()).slice(2),'price = '+value)
  }
  await snap('line-diff');
}
