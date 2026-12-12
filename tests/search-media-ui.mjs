// Isolated Chromium and a private bridge port. No account data is imported.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { cp, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { join,resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { tmpdir } from "node:os";
import { createInterface } from "node:readline";
import { createServer } from "node:net";
import { setTimeout as wait } from "node:timers/promises";

const {chromium}=createRequire(join(process.cwd(),"package.json"))("playwright");
const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../plugins/google-search/",import.meta.url));
const live=process.argv.includes("--public");
const tmp=await mkdtemp(join(tmpdir(),"codex-search-media-"));
const ext=join(tmp,"extension");
const portProbe=createServer().listen(0,"127.0.0.1");
await once(portProbe,"listening");
const port=String(portProbe.address().port);
await new Promise(r=>portProbe.close(r));
await cp(join(root,"extension"),ext,{recursive:true});
const contract=join(ext,"bridge-contract.mjs");
const original=await readFile(contract,"utf8");
assert.match(original,/defaultPort = 15552/);
await writeFile(contract,original.replace("defaultPort = 15552","defaultPort = "+port));
const launch=name=>spawn(process.execPath,[join(root,name)],{env:{...process.env, CODEX_SEARCH_TEST_PROTOCOL:"1",CODEX_SEARCH_PORT:port},
  windowsHide:true,stdio:["pipe","pipe","inherit"]});
const relay=launch("relay.mjs");
let context,api;
try{
  await once(relay.stdout,"data",{signal:AbortSignal.timeout(6000)});
  api=launch("server.mjs");
  const reader=createInterface({input:api.stdout});
  let seq=0,created=0;
  const request=async(method,params)=>{
    const reply=once(reader,"line",{signal:AbortSignal.timeout(40000)});
    api.stdin.write(JSON.stringify({jsonrpc:"2.0",method,id:++seq,params})+"\n");
    const packet=JSON.parse((await reply)[0]);
    assert.equal(packet.id,seq);
    assert.ok(packet.result);
    return packet.result;
  };
  await request("initialize",{protocolVersion:"2025-06-18",capabilities:{},clientInfo:{name:"media-acceptance",version:"1"}});
  api.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n');
  const call=(name,args)=>request("tools/call",{name,arguments:{...args,output_format:"raw"}});
  context=await chromium.launchPersistentContext(join(tmp,"profile"),{headless:true,channel:"chromium",
    args:["--disable-extensions-except="+ext,"--load-extension="+ext,"--disable-background-networking",
      ...(live?[]:["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"])]});
  context.on("page",()=>created++);
  if(!live)await context.route(/^https:\/\//,async route=>{
    const url=new URL(route.request().url());
    if(url.hostname!=="www.google.com")return route.abort();
    const mode=url.searchParams.get("udm");
    let markup="Google";
    if(mode==="2"){
      markup=[1,2].map(n=>'<div data-docid="d'+n+'" data-lpage="https://example.org/i'+n+'"><img alt="Logo '+n+'"></div>').join("")+
        '<script>setTimeout(()=>{document.querySelectorAll("img").forEach((img,i)=>{img.src="https://encrypted-tbn0.gstatic.com/images?q=sample"+i})},1250)</script>';
    }
    if(mode==="7"){
      markup=["2:02:21","6:14:07"].map((t,n)=>'<section><a href="https://www.youtube.com/watch?v=example'+n+'">'+
        '<h3>Python Full Course</h3></a><span role="button" aria-label="Video Python Full Course. '+t+'">'+t+'</span>'+
        '<span>00:00:11</span></section>').join("");
    }
    return route.fulfill({contentType:"text/html; charset=utf-8",body:"<!doctype html><body><main>"+markup+"</main></body>"});
  });
  const boot=context.serviceWorkers()[0]||await context.waitForEvent("serviceworker",{timeout:8000});
  const popup=await context.newPage();
  await popup.goto(new URL("popup.html",boot.url()).href);
  await popup.waitForSelector("#dot[data-state=ready]",{timeout:14000});
  const state=(await call("capabilities",{})).structuredContent;
  const manifest=JSON.parse(await readFile(join(ext,"manifest.json"),"utf8"));
  assert.equal(state.bridge.extension_version,manifest.version);
  assert.equal(state.bridge.profile_reader_version,manifest.version);
  const host=await context.newPage();
  await host.goto("https://www.google.com/",{waitUntil:"domcontentloaded",timeout:20000});
  console.log("Google",state.plugin_version,manifest.version,live?"public":"controlled");
  const evidence=[];
  for(const visibility of ["hidden","visible"])for(const mode of ["images","videos"]){
    if(process.argv.includes("--only-images")&&mode!=="images")continue;
    const before=created;
    const pages=context.pages().map(p=>p.url());
    const request=mode==="images"?{query:"Python logo",image_size:"large",image_color:"blue"}:
      {query:"Python tutorial",video_duration:"long"};
    const packet=await call("search",{...request,mode,limit:2,visibility});
    const r=packet.structuredContent;
    await wait(300);
    const report=packet.content[0].text;
    const rows=r.results??[];
    const durations=rows.map(x=>x.duration);
    const matches=rows.filter(x=>mode==="images"?/^https?:\/\//u.test(x.image_url||x.thumbnail_url):
      x.duration&&x.duration.split(":").reduce((n,s)=>n*60+Number(s),0)>1200);
    const clean=visibility==="visible"?created-before===1:created===before&&r.tab_check?.created===0&&r.tab_check?.new_tabs===0;
    const display=mode==="videos"?matches.every(x=>report.includes(x.duration)):matches.every(x=>report.includes(x.image_url||x.thumbnail_url));
    const ok=r.status==="ok"&&r.visibility===visibility&&r.source==="browser_extension"&&rows.length===2&&matches.length===2&&display&&clean;
    console.log(visibility,mode,r.status,"matches",matches.length,"of",rows.length,"tabs",created-before,"report",display,"times",durations.join(" "),"ok",ok);
    evidence.push({at:new Date().toISOString(),plugin:state.plugin_version,extension:manifest.version,live,visibility,mode,
      status:r.status,created:created-before,tab_check:r.tab_check,transport:r.hidden_transport,display,
      rows:rows.map(x=>({title:x.title?.slice(0,95),page:x.url,preview:x.thumbnail_url,original:x.image_url,duration:x.duration})),ok});
    if(process.env.SEARCH_MEDIA_PROOF)await writeFile(process.env.SEARCH_MEDIA_PROOF,evidence.map(x=>JSON.stringify(x)).join("\n")+"\n");
    assert.deepEqual(context.pages().map(p=>p.url()),pages);
    if(!live&&mode==="videos")assert.deepEqual(durations,["2:02:21","6:14:07"]);
    if(!ok)process.exitCode=2;
    if(["blocked","consent_required","sign_in_required"].includes(r.status))throw Error("Provider requires verification. No more requests.");
  }
}finally{
  await context?.close();
  for(const child of [relay,api])if(child&&child.exitCode===null)child.kill();
  await rm(tmp,{recursive:true,force:true,maxRetries:3});
}
