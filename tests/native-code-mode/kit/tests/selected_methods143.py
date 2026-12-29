"""Exercise resolved package launchers, a language preflight and an edit in one App Server cell."""
from pathlib import Path
import json,hashlib
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
# The expected results are small independently computable examples. No code is taken from package metadata.
samples=[
 (48,'python','scipy','import numpy as np\nfrom scipy.stats import bootstrap\nx = np.arange(6.)\nb = bootstrap((x, x + 2), lambda u, v: np.median(v) - np.median(u), paired=True, vectorized=False, n_resamples=120, method="percentile", random_state=42)\nprint(float(b.confidence_interval.low), float(b.confidence_interval.high))','2.0 2.0'),
 (52,'python','scipy','from scipy.stats import spearmanr\nprint(round(float(spearmanr([2, 5, 8], [40, 30, 10]).statistic), 3))','-1.0'),
 (55,'python','numpy','from numpy import quantile\nprint(*[round(float(q), 2) for q in quantile(range(11), [.90, .99])])','9.0 9.9'),
 (57,'bun','simple-statistics','import { sampleVariance, median } from "simple-statistics";\nconst obs: number[] = [1, 2, 3];\nconsole.log(sampleVariance(obs), median(obs));','1 2'),
 (59,'node','simple-statistics','const stat = await import("simple-statistics");\nconst series = [1, 2, 3];\nnodeRepl.write([stat.sampleCorrelation(series, [3, 2, 1]), stat.sampleVariance(series)].join(" "));','-1 1'),
 (61,'node','d3-array','const { quantile } = await import("d3-array");\nnodeRepl.write(String(quantile([0, 10, 20], .75)));','15'),
 (62,'bun','d3-array','import { quantile } from "d3-array";\nconst delays: number[] = [0, 10, 20];\nconsole.log(quantile(delays, .95));','19'),
 (63,'node','semver','const { default: semver } = await import("semver");\nnodeRepl.write(["2.2.9", "2.3.0", "2.9.5", "3.0.0"].filter(v => semver.satisfies(v, "^2.3.0")).join(" "));','2.3.0 2.9.5'),
 (64,'powershell','PSScriptAnalyzer',"Import-Module PSScriptAnalyzer -ErrorAction Stop\n$rules = Invoke-ScriptAnalyzer -ScriptDefinition 'gci .' -IncludeRule PSAvoidUsingCmdletAliases\n[Console]::WriteLine($rules.RuleName)",'PSAvoidUsingCmdletAliases'),
 (6,'r','r','x <- 1:3\ny <- c(3, 5, 7)\nfit <- lm(y ~ x)\ncat(unname(coef(fit)))','1 2'),
]
cell=r"""
const get = async args => {
  let reply = await tools.mcp__native_js__js({ ...args, output_format: "raw" });
  let v = reply.structuredContent;
  const id = v?.job_id;
  for(let n=0;v?.state==="running" && n<12;n++){
    if(!id || id!==v.job_id)throw Error("job id");
    reply=await tools.mcp__native_js__js({title:args.title, job_id:id,wait_ms:15000,output_format:"raw"});
    v=reply.structuredContent;
  }
  if(reply.isError || v?.state==="running" || (v?.exit_code??0)!==0){
    const msg = v?.stderr?.text ?? reply.content?.find(x=>x.type==="text")?.text;
    throw Error(args.title+" "+String(msg).slice(0,220));
  }
  return [v,(v?.stdout?.text??reply.content?.find(x=>x.type==="text")?.text??"").trim()];
};
const [catalog]=await get({title:"Подобрать средства для десяти расчётов",op:"help",inputs:{queries:jobs.map(j=>j.query)}});
if(catalog.results.length!==jobs.length)throw Error("query count");
const rows=[];
for(const [i,job] of jobs.entries()){
  const {selection:s}=catalog.results[i];
  try{
    if((s?.name??s?.language)!==job.name||s?.language!==job.lang)throw Error("selection "+JSON.stringify(s)?.slice(0,120));
    const title="Выполнить пример "+job.name;
    const code=job.code;
    let output,after=null,check=null,ts=false;
    if(job.lang==="r"){
      if(s.check!=="doctor"||s.preflight?.op!=="doctor"||s.preflight.language!==s.language)throw Error("preflight");
      const [,text]=await get({title:"Проверить путь к выбранной среде",op:s.preflight.op,language:s.preflight.language});
      check=JSON.parse(text).languages.r.state;
      if(check!=="found")throw Error("missing runtime");
      const a={title,language:s.language};
      const [,raw]=await get({...a,code_ref:ref,code});
      output=raw;
      const [,updated]=await get({...a,title:"Изменить калибровку по второй строке",edit:{ref,changes:[{start:2,end:2,text:"y <- c(4, 7, 10)"}]}});
      after=updated;
    }else{
      const launch=s.launch;
      if(!launch||launch.language!==job.lang||Object.keys(launch).some(k=>!["language","source_type"].includes(k)))throw Error("unexpected launch "+JSON.stringify(launch));
      ts=launch.source_type==="typescript";
      const [,raw]=await get({...launch,title,code});
      output=raw;
    }
    rows.push({id:job.id,language:s.language,name:s.name??s.language,ts,check,output,after});
  } catch(e){ rows.push({id:job.id,failed:String(e).slice(0,280)}); }
}
text(JSON.stringify(rows));
"""
def make(ids,ref):
    mat=json.loads(Path(__file__).with_name("selection-cases-143.json").read_bytes())
    data=[dict(id=i,lang=l,name=n,query=mat[i][2],code=c) for i,l,n,c,_ in samples if i in ids]
    return '// @exec: {"yield_time_ms":60000}\nconst jobs='+json.dumps(data,ensure_ascii=False)+';\nconst ref='+json.dumps(ref)+';\n'+cell
def check(row):
    i=row['id']; _,lang,name,_,want=next(t for t in samples if t[0]==i)
    assert row==dict(id=i,language=lang,name=name,ts=lang=='bun',check='found'if lang=='r'else None,output=want,after='1 3' if lang=='r'else None),str(row)[:335]
