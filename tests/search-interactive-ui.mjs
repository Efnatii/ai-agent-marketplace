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

const assistant=process.argv.includes("--assistant");
const google=root.includes("google-search");
const host=assistant?(google?"gemini.google.com":"alice.yandex.ru"):"www.google.com";
const tmp=await mkdtemp(join(tmpdir(),"codex-search-chat-"));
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
let context,api,site;
try{
  await once(relay.stdout,"data",{signal:AbortSignal.timeout(6000)});
  api=launch("server.mjs");
  const reader=createInterface({input:api.stdout});
  let seq=0,created=0;
  const request=async(method,params)=>{
    const reply=once(reader,"line",{signal:AbortSignal.timeout(66000)});
    api.stdin.write(JSON.stringify({jsonrpc:"2.0",method,id:++seq,params})+"\n");
    const packet=JSON.parse((await reply)[0]);
    assert.equal(packet.id,seq);
    assert.ok(packet.result);
    return packet.result;
  };
  await request("initialize",{protocolVersion:"2025-06-18",capabilities:{},clientInfo:{name:"chat-acceptance",version:"1"}});
  api.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n');
  const call=(name,args)=>request("tools/call",{name,arguments:{...args,output_format:"raw"}});
  // A page router cannot see requests from an offscreen extension document.
  // Serve the fixture on loopback with an ephemeral key trusted only by this test profile.
  const {execFileSync}=await import("node:child_process");
  const {createHash,X509Certificate}=await import("node:crypto");
  const {createServer:localSite}=await import("node:https");
  const pem=join(tmp,"fixture.pem"),key=join(tmp,"fixture-key.pem");
  const openssl=process.env.OPENSSL_BIN ?? (process.platform==="win32"?"C:/Program Files/Git/usr/bin/openssl.exe":"openssl");
  execFileSync(openssl,["req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1",
    "-nodes","-days","1","-subj","/CN="+host,"-addext","subjectAltName=DNS:"+host,
    "-keyout",key,"-out",pem],{windowsHide:true,stdio:"pipe"});
  const cert=await readFile(pem);
  const pin=createHash("sha256").update(new X509Certificate(cert).publicKey.export({format:"der",type:"spki"})).digest("base64");
  let scenario="ready", sent=0, productOpens=0;
  site=localSite({cert,key:await readFile(key)},(request,response)=>{
    const url=new URL(request.url,"https://"+host);
    if(request.headers.host!==host)return response.writeHead(404).end();
    const render=body=>response.writeHead(200,{"content-type":"text/html; charset=utf-8","cache-control":"no-store"}).end("<!doctype html><body>"+body+"</body>");
    if(assistant && url.pathname!=="/count"){
      if(scenario==="frame-denied")return response.writeHead(200,{"content-security-policy":"frame-ancestors 'none'",
        "content-type":"text/html"}).end("<body>Not embeddable</body>");
      const history=url.pathname.endsWith("/test-flow");
      const answer=s=>google?"<model-response><message-content>"+s+"</message-content></model-response>":
        '<div class="MessageBubble-Container_type_text"><div data-testid="markdown-text">'+s+'</div></div>';
      const input=google?'<rich-textarea><div role="textbox" class="ql-editor" contenteditable="true"></div></rich-textarea>':
        '<textarea class="AliceInput-Textarea"></textarea>';
      const path=google?"/app/test-flow":"/test-flow";
      return render((history?answer("54"):"")+'<main>'+input+'<button aria-label="Отправить">Send</button></main>'+
        '<script>if(window!==top && window.open("about:blank","_blank"))throw Error("unexpected popup");'+
        'document.querySelector("button").onclick=()=>{const t=document.querySelector("textarea,[role=textbox]");'+
        'if ((t.value??t.textContent).trim()!=='+JSON.stringify(history?"Какое слово?":"Запомни кедр. Сколько будет 45 плюс 9?")+
        ')return;fetch("/count");t.value="";t.innerText="";window.history.replaceState(null,"","'+path+'");'+
        'document.body.insertAdjacentHTML("beforeend",'+JSON.stringify(answer(history?"кедр":"54"))+');};</script>');
    }
    if(url.pathname==="/")return render("Host");
    if(url.pathname==="/count"){sent++;return render("ok");}
    if(url.pathname==="/viewer"){productOpens++;return render("ok");}
    if(url.searchParams.get("udm")==="28"){
      return render('<div data-pid="2345" data-cid="4567"><product-viewer-entrypoint>'+
        '<div class="gkQHve">Running Shoe</div><span class="DzWaXc">80 €</span><span class="WJMUdc">Shop One</span>'+
        '<div role="button" aria-label="Running Shoe. 80 €. Shop One.">Product</div></product-viewer-entrypoint></div>'+
        '<script>document.querySelector("[role=button]").onclick=()=>{fetch("/viewer");'+
        'document.body.insertAdjacentHTML("beforeend",'+JSON.stringify('<div role="dialog" aria-label="Running Shoe">'+
          '<a href="https://different.example/item1">Shop Two</a><a href="https://example.org/shoes/123?srsltid=unused">Shop One</a>'+
          '<button aria-label="Закрыть" onclick="this.parentNode.remove()">Close</button></div>')+');}</script>');
    }
    const turn=value=>'<div data-subtree="aimc"><div data-container-id="main-col"><span>'+value+'</span>'+
      '<span data-snt>Toolbar</span></div></div>';
    const user=scenario==="wrong"?"other":"original";
    return render('<a aria-label="Google Account: Test ('+user+'@example.org)">Profile</a>'+turn("36")+
      '<textarea class="ITIRGe" placeholder="Задайте вопрос">'+(scenario==="draft"?"написано":"")+'</textarea>'+
      '<button aria-label="Отправить">Send</button><script>'+
      'if(window!==top && window.open("about:blank","_blank"))throw Error("unexpected popup");'+
      'const u=new URL(location.href);const prior=u.searchParams.has("mstk");u.searchParams.set("mstk","thread-private");'+
      'u.searchParams.set("mtid","stable-id");history.replaceState(null,"",u);'+
      'document.querySelector("button").onclick=()=>{if(prior&&document.querySelector("textarea").value==="Какое слово?"){'+
      'fetch("/count");document.querySelector("textarea").value="";setTimeout(()=>{'+
      'u.searchParams.set("mstk","new-private");history.replaceState(null,"",u);'+
      'document.body.insertAdjacentHTML("beforeend",'+JSON.stringify(turn("Белка"))+');},480);}};'+
      'if(window!==top && window.innerWidth>0){const send=document.querySelector("button");'+
      'const submit=send.onclick;send.remove();document.querySelector("textarea").onkeydown=e=>{if(e.key==="Enter")submit()}}'+
      '</script>');
  });
  site.listen(0,"127.0.0.1");
  await once(site,"listening");
  context=await chromium.launchPersistentContext(join(tmp,"profile"),{headless:true,channel:"chromium",
    args:["--disable-extensions-except="+ext,"--load-extension="+ext,"--disable-background-networking","--no-proxy-server",
      "--ignore-certificate-errors-spki-list="+pin,
      "--host-resolver-rules=MAP "+host+" 127.0.0.1:"+site.address().port+", MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]});
  context.on("page",()=>created++);
  const boot=context.serviceWorkers()[0]||await context.waitForEvent("serviceworker",{timeout:8000});
  const popup=await context.newPage();
  await popup.goto(new URL("popup.html",boot.url()).href);
  await popup.waitForSelector("#dot[data-state=ready]",{timeout:14000});
  const profile=identity=>popup.evaluate(async identity=>chrome.storage.local.set({
    googleAccounts:[{index:0,email:identity+"@example.org",name:"Control"}],googleRefreshStatus:"ok",googleAccount:0
  }),identity);
  if(assistant){
    const chat=async conversation_id=>{
      const before=created;
      const response=await call("search",{mode:"chat",query:conversation_id?"Какое слово?":"Запомни кедр. Сколько будет 45 плюс 9?",
        visibility:"hidden",...(conversation_id?{conversation_id}:{})});
      const r=response.structuredContent;
      console.log(host,scenario,r.status,r.hidden_transport,sent,"submits",created-before,"tabs");
      assert.equal(created,before);
      assert.equal(r.tab_check?.created,0);
      assert.equal(r.tab_check?.new_tabs,0);
      if(scenario==="frame-denied"){
        assert.equal(r.status,"hidden_render_unavailable");
        assert.ok(!r.answer);
        return;
      }
      assert.equal(r.status,"ok");
      assert.equal(r.answer,conversation_id?"кедр":"54");
      assert.equal(r.hidden_transport,"offscreen_frame");
      assert.ok(r.conversation_id);
      if(conversation_id)assert.equal(r.conversation_id,conversation_id);
      return r.conversation_id;
    };
    const id=await chat();
    await chat(id);
    scenario="frame-denied";
    await chat();
    assert.equal(sent,2);
  } else {
  await profile("original");
  const check=async (visibility,conversation_id,status="ok",mode="ai_mode")=>{
    const start=created, submits=sent;
    const args={mode,visibility,limit:2,query:mode==="shopping"?"shoes":conversation_id?"Какое слово?":"Запомни слово белка, сколько 29+7?",
      ...(conversation_id?{conversation_id}:{})};
    const packet=await call("search",args);
    const r=packet.structuredContent;
    console.log(mode,visibility,scenario,r?.status,r?.hidden_transport??"tab",r?.answer??r?.results?.[0]?.url??"",created-start,"tabs");
    assert.equal(r?.status,status);
    if(visibility==="hidden"){assert.equal(created,start);assert.equal(r.tab_check?.created,0);assert.equal(r.tab_check?.new_tabs,0);}
    assert.equal(sent-submits,status==="ok"&&conversation_id?1:0);
    if(status!=="ok")return;
    if(mode==="shopping"){assert.equal(r.results[0].url,"https://example.org/shoes/123");return;}
    assert.ok(r.account_verified);
    assert.ok(r.conversation_id);
    assert.equal(r.answer,conversation_id?"Белка":"36");
    if(conversation_id)assert.equal(r.conversation_id,conversation_id);
    assert.doesNotMatch(JSON.stringify(packet),/thread-private|new-private|stable-id|original@example/);
    return r.conversation_id;
  };
  for (const access of ["visible","hidden","hidden"]) {
    const id=await check(access);
    await check(access,id);
    await check(access,null,"ok","shopping");
    if(access==="visible"){
      scenario="draft";
      await check(access,id,"chat_draft_present");
      scenario="wrong";
      await check(access,id,"google_account_mismatch");
      scenario="changed";
      await profile("changed");
      await check(access,id,"conversation_unavailable");
      await profile("original");
      scenario="ready";
    }
    if(access==="hidden" && sent===2){const host=await context.newPage();await host.goto("https://www.google.com/");}
  }
  assert.equal(sent,3);
  assert.equal(productOpens,3);
  console.log("12 controlled checks passed. Three follow-ups and three product views.");
  }
}finally{
  await context?.close();
  site?.close();
  for(const child of [relay,api])if(child&&child.exitCode===null)child.kill();
  await rm(tmp,{recursive:true,force:true,maxRetries:3});
}
