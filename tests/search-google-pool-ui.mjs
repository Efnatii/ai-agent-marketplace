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
const tmp=await mkdtemp(join(tmpdir(),"codex-search-pool-"));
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
  await request("initialize",{protocolVersion:"2025-06-18",capabilities:{},clientInfo:{name:"pool-acceptance",version:"1"}});
  api.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n');
  const call=(name,args)=>request("tools/call",{name,arguments:{...args,output_format:"raw"}});
  context=await chromium.launchPersistentContext(join(tmp,"profile"),{headless:true,channel:"chromium",
    args:["--disable-extensions-except="+ext,"--load-extension="+ext,"--disable-background-networking",
      "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]});
  context.on("page",()=>created++);
  // No existing tab. Three accounts and a fourth position repeating the first.
  let fault="";
  let people=["alpha","beta","gamma"],wrong=false,probes=0,searches=0;
  await context.route(/^https:\/\//,async route=>{
    const url=new URL(route.request().url());
    const render=markup=>route.fulfill({contentType:"text/html; charset=utf-8",body:"<!doctype html><body>"+markup+"</body>"});
    if(url.hostname!=="www.google.com")return route.abort();
    if(url.pathname==="/"&&!url.searchParams.has("authuser")){await wait(850);return render("<h1>Google</h1>");}
    const idx=Number(url.searchParams.get("authuser"));
    const who=people[idx]??(idx===3?people[0]:undefined);
    const label=name=>name?'<a aria-label="Аккаунт Google: Alex ('+name+'@example.org)">A</a>':"";
    if(url.pathname==="/"&&url.searchParams.has("authuser")&&!url.searchParams.has("q")){
      probes++;
      if(fault==="blocked"&&idx===1)return route.fulfill({status:429,body:"Too Many Requests"});
      if(fault==="unreadable")return render("<main>Loading</main>");
      if(fault==="logout")return render('<a href="https://accounts.google.com/ServiceLogin">Войти</a>');
      return render('<header>'+label(who)+'</header>');
    }
    if(url.pathname!=="/search")return route.abort();
    searches++;
    const rows=[1,2].map(n=>'<a href="https://example.org/'+who+'/'+n+'"><h3>Document '+n+'</h3></a>').join("");
    return render('<header>'+label(wrong?"other":who)+'</header><main id="search">'+rows+'</main>');
  });
  const boot=context.serviceWorkers()[0]||await context.waitForEvent("serviceworker",{timeout:8000});
  const popup=await context.newPage();
  await popup.goto(new URL("popup.html",boot.url()).href);
  await popup.waitForSelector("#dot[data-state=ready]",{timeout:14000});
  const state=(await call("capabilities",{})).structuredContent;
  const manifest=JSON.parse(await readFile(join(ext,"manifest.json"),"utf8"));
  assert.equal(state.bridge.extension_version,manifest.version);
  assert.equal(state.bridge.profile_reader_version,manifest.version);

  const proof=[];
  const log=async(test,more)=>{
    console.log(test,...Object.values(more));
    proof.push({at:new Date().toISOString(),plugin:state.plugin_version,extension:manifest.version,controlled:true,test,...more,ok:true});
    if (process.env.SEARCH_POOL_PROOF) await writeFile(process.env.SEARCH_POOL_PROOF,proof.map(x=>JSON.stringify(x)).join("\n")+"\n");
  };
  const button=n=>popup.locator('.account-button[data-index="'+n+'"]');
  const expectUI=async(n,login)=>{
    await popup.waitForFunction(([n,login])=>document.querySelector("#account-count").innerText==="3"&&
      document.querySelector("#selected-slot").innerText==="#"+n&&document.querySelector("#selected-email").innerText===login+"@example.org"&&
      document.querySelectorAll(".account-button[aria-pressed=true]").length===1&&!document.querySelector("#refresh").disabled,[n,login],{timeout:8000});
    assert.equal(await button(n).getAttribute("aria-pressed"),"true");
  };
  const refresh=async(n,login,expectedTabs)=>{
    const original=context.pages().map(p=>p.url()),start=created,queries=probes;
    const packet=await call("refresh_accounts",{});
    const result=packet.structuredContent;
    if(result.refresh_status!=="ok")console.error("Refresh failed",result.status,result.refresh_status,created-start,probes-queries);
    assert.equal(result.refresh_status,"ok");
    assert.deepEqual(result.accounts,[0,1,2]);
    assert.equal(result.current_account,n);
    assert.ok(!JSON.stringify(packet).includes("@example.org"));
    await expectUI(n,login);
    assert.equal(probes-queries,4);
    assert.equal(created-start,expectedTabs);
    assert.deepEqual(original,context.pages().map(p=>p.url()));
    await log(expectedTabs?"cold scan":"refresh with existing tab",{selected:n,slots:result.accounts.length,probes:probes-queries,tabs:created-start});
  };
  const search=async(n,visibility,force=false)=>{
    const original=context.pages().map(p=>p.url()),start=created;
    const packet=await call("search",{query:"documentation",mode:"web",visibility,limit:2,...(force?{google_account:n}:{})});
    const result=packet.structuredContent;
    assert.equal(result.status,wrong?"google_account_mismatch":"ok");
    assert.equal(result.visibility,visibility);
    if(wrong)assert.equal(result.results?.length,0);
    else{
      assert.equal(result.account_verified,true);
      assert.equal(result.google_account,n);
      assert.deepEqual(result.results.map(r=>r.url),[1,2].map(v=>"https://example.org/"+people[n]+"/"+v));
      assert.ok(!JSON.stringify(packet).includes("@example.org"));
    }
    if(visibility==="hidden"){assert.equal(result.tab_check?.created,0);assert.equal(result.tab_check?.new_tabs,0)}
    assert.deepEqual(original,context.pages().map(p=>p.url()));
    assert.equal(created-start,visibility==="visible"?1:0);
    await log(wrong?"wrong marker":force?"explicit override":"menu selection",{slot:n,visibility,status:result.status,tabs:created-start,count:result.results.length});
  };
  await refresh(0,"alpha",1);
  assert.equal(searches,0,"Reading an account list must never submit a search");
  const external=await context.newPage();
  await external.goto("https://www.google.com/");
  for(const [failure,status,steps] of [["blocked","blocked",2],["unreadable","failed",1]]){
    fault=failure;
    const start=probes;
    const r=(await call("refresh_accounts",{})).structuredContent;
    assert.equal(r.refresh_status,status);
    assert.deepEqual(r.accounts,[0,1,2]);
    assert.equal(probes-start,steps);
    await popup.waitForFunction(()=>document.querySelector("#summary").hidden&&
      document.querySelectorAll(".account-button:disabled").length===3);
    assert.equal(await popup.locator(".account-button[aria-pressed=true]").count(),0);
    const notice=await popup.locator("#notice").innerText();
    assert.match(notice,/сохранённый список/iu);
    assert.doesNotMatch(notice,/Яндекс/iu);
    if(failure==="blocked"&&process.env.SEARCH_STALE_SCREEN)await popup.locator("body").screenshot({path:process.env.SEARCH_STALE_SCREEN});
    const check=(await call("search",{query:"documentation",mode:"web",visibility:"hidden",google_account:1})).structuredContent;
    assert.ok(["blocked","google_account_unavailable"].includes(check.status));
    assert.equal(searches,0);
    await log("preserved on "+failure,{status,probes:probes-start,accounts:r.accounts.length,searches});
    fault="";
    await refresh(0,"alpha",0);
  }
  fault="logout";
  const signedOut=(await call("refresh_accounts",{})).structuredContent;
  assert.equal(signedOut.refresh_status,"empty");
  assert.deepEqual(signedOut.accounts,[]);
  await popup.waitForFunction(()=>document.querySelector("#account-count").innerText==="0");
  await log("confirmed sign-out",{accounts:0,searches});
  fault="";
  await refresh(0,"alpha",0);
  for(const n of [0,1,2,0]){
    await button(n).press("Enter");
    await expectUI(n,people[n]);
    await popup.reload();
    await expectUI(n,people[n]);
    await search(n,"hidden");
    await search(n,"visible");
  }
  await search(2,"hidden",true);
  await expectUI(0,"alpha");
  wrong=true;
  await search(0,"visible");
  await search(0,"hidden");
  wrong=false;
  const before=created,sent=searches;
  const missing=(await call("search",{query:"documentation",mode:"web",google_account:9,visibility:"visible"})).structuredContent;
  assert.equal(missing.status,"google_account_unavailable");
  assert.equal(created,before);
  assert.equal(searches,sent);
  await log("missing slot",{status:missing.status,requests:0,tabs:0});
  people=["beta","gamma","alpha"];
  await refresh(2,"alpha",0);
  await search(2,"hidden");
  people=["alpha","beta","gamma"];
  await refresh(0,"alpha",0);
  await search(0,"hidden");
  assert.equal(external.isClosed(),false);
  console.log("OK",proof.length,"cases. Initial identity and number restored");
}finally{
  await context?.close();
  for(const child of [relay,api])if(child&&child.exitCode===null)child.kill();
  await rm(tmp,{recursive:true,force:true,maxRetries:3});
}
