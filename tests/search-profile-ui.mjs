// Isolated Chromium on controlled pages. No user login, profile, or live search is used.
// Run with Node.js 24 from a directory with Playwright and its Chromium installed.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { cp, mkdtemp, readFile, rm, writeFile, unlink } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { tmpdir } from "node:os";
import { createInterface } from "node:readline";
import { setTimeout as sleep } from "node:timers/promises";
import { createServer } from "node:net";

const { chromium } = createRequire(join(process.cwd(),"package.json"))("playwright");
const root = fileURLToPath(new URL("../plugins/yandex-search/",import.meta.url));
const session = await mkdtemp(join(tmpdir(),"codex-search-ui-"));
const ext = join(session,"extension");
const reserve = createServer().listen(0,"127.0.0.1");
await once(reserve,"listening");
const port = String(reserve.address().port);
await new Promise(resolve=>reserve.close(resolve));
await cp(join(root,"extension"),ext,{recursive:true});
const contract = join(ext,"bridge-contract.mjs");
const original = await readFile(contract,"utf8");
assert.match(original,/defaultPort = 15552/);
await writeFile(contract,original.replace("defaultPort = 15552","defaultPort = "+port));
const cold = process.argv.includes("--on-demand");
const runtime = cold ? join(session,"runtime") : root;
const env = { ...process.env, CODEX_SEARCH_TEST_PROTOCOL:"1", CODEX_SEARCH_PORT: port };
if (cold) {
  await cp(root,runtime,{recursive:true});
  await cp(contract,join(runtime,"bridge-contract.mjs"));
  delete env.CODEX_SEARCH_PORT;
}
const launch = name => spawn(process.execPath,[join(runtime,name)],{
  env, windowsHide:true,stdio:["pipe","pipe","inherit"],
});
const relay=cold ? null : launch("relay.mjs");
let context, server;
try {
  if(relay)await Promise.race([once(relay.stdout,"data"),once(relay,"exit").then(()=>{throw Error("Relay closed")})]);
  server=launch("server.mjs");
  const lines=createInterface({input:server.stdout});
  let next=0;
  const request = async (method,params)=>{
    const id=++next;
    const message = new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(Error("Timed out: "+method)),35000);
      lines.once("line",line=>{
        clearTimeout(timer);
        const reply=JSON.parse(line);
        if(reply.id!==id||reply.error)reject(Error("Unexpected MCP response"));
        else resolve(reply.result);
      });
    });
    server.stdin.write(JSON.stringify({jsonrpc:"2.0",id,method,params})+"\n");
    return message;
  };
  await request("initialize",{protocolVersion:"2025-06-18",capabilities:{},clientInfo:{name:"profile-ui",version:"1"}});
  server.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n');
  const call = (name,args={})=>request("tools/call",{name,arguments:{...args,output_format:"raw"}});
  const launchProfile=()=>chromium.launchPersistentContext(join(session,"profile"),{
    channel:"chromium",headless:true,viewport:{width:360,height:600},
    args:["--disable-extensions-except="+ext,"--load-extension="+ext,"--disable-background-networking",
      "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
  });
  const upgrade=process.argv.find(arg=>arg.startsWith("--upgrade-from="))?.slice("--upgrade-from=".length);
  const manifest=JSON.parse(await readFile(join(ext,"manifest.json"),"utf8"));
  const entry="background-"+manifest.version+".mjs";
  assert.equal(manifest.background.service_worker,entry);
  assert.ok((await readFile(join(ext,entry),"utf8")).includes("worker.mjs?v="+manifest.version));
  assert.ok((await readFile(join(ext,"worker.mjs"),"utf8")).includes("yandex-accounts.mjs?v="+manifest.version));
  if(upgrade){
    assert.ok(!cold);
    const old=JSON.parse(await readFile(join(upgrade,"manifest.json"),"utf8"));
    assert.notEqual(old.background.service_worker,entry);
    assert.equal(old.key,manifest.key);
    await cp(upgrade,ext,{recursive:true});
    await writeFile(contract,original.replace("defaultPort = 15552","defaultPort = "+port));
    context=await launchProfile();
    const previous=context.serviceWorkers()[0]||await context.waitForEvent("serviceworker",{timeout:9000});
    const panel=await context.newPage();
    await panel.goto(new URL("popup.html",previous.url()).href);
    await panel.waitForSelector("#dot[data-state=ready]");
    await panel.evaluate(()=>chrome.storage.local.set({visibility:"hidden",yandexRefreshStatus:"profile_page",popupProvider:"yandex"}));
    await panel.reload();
    await panel.waitForSelector("#notice[data-error=true]");
    await context.close();
    context=null;
    const previousWorker=old.background.service_worker;
    assert.match(previousWorker,/^(?:worker|background-\d+\.\d+\.\d+)\.mjs$/u);
    if(previousWorker.startsWith("background-"))await unlink(join(ext,previousWorker));
    await cp(join(root,"extension"),ext,{recursive:true});
    await writeFile(contract,original.replace("defaultPort = 15552","defaultPort = "+port));
    console.log("Upgrade on the same path and profile from",old.version,"to",manifest.version);
  }
  context=await launchProfile();
  let current="first", switches=0, created=0, allowChange=true, delayed=false;
  let widget=false, marker="", duplicate=false;
  let useFrame=false, topReads=0, frameReads=0, slowChange=false;
  const users=["first","second","third"];
  let submits=0, buttonClicks=0, draft=false;
  context.on("console",msg=>{
    if(msg.text()==="test-alice-submit"&&msg.page()?.url().startsWith("https://alice.yandex.ru/"))submits++;
    if(msg.text()==="test-alice-click"&&msg.page()?.url().startsWith("https://alice.yandex.ru/"))buttonClicks++;
  });
  const avatar=login=>"https://avatars.mds.yandex.net/get-yapic/12345/"+(duplicate?"shared":login)+"-1/";
  context.on("page",()=>{created++});
  await context.route(/^https:\/\//,async route=>{
    const address=new URL(route.request().url());
    const render=body=>route.fulfill({contentType:"text/html; charset=utf-8",body:"<!doctype html><body>"+body+"</body>"});
    if (address.origin==="https://alice.yandex.ru") {
      const history=address.pathname==="/test-thread";
      const answer='<div class="MessageBubble-Container_type_text"><div data-testid="markdown-text"><p class="FuturisMarkdown">';
      return render((history?answer+'17</p></div></div>':'')+
        '<main><textarea class="AliceInput-Textarea">'+(draft?'user draft':'')+'</textarea>'+
        '<button class="StandaloneOknyx StandaloneOknyx_arrow" aria-label="Отправить" data-testid="oknyx">Send</button></main>'+
        '<script>const input=document.querySelector("textarea"),button=document.querySelector("button");'+
        'input.addEventListener("input",()=>setTimeout(()=>{input.dataset.ready="yes"},1000));'+
        'button.onclick=()=>console.log("test-alice-click");'+
        'setTimeout(()=>{input.onkeydown=event=>{if(event.key!=="Enter"||!input.value||!input.dataset.ready)return;event.preventDefault();console.log("test-alice-submit");'+
        'const u=document.createElement("div");u.className="Message_from_user";u.innerHTML="<p class=FuturisMarkdown>user echo</p>";document.body.appendChild(u);'+
        'input.value="";window.history.replaceState(null,"","/test-thread");'+
        'setTimeout(()=>document.body.insertAdjacentHTML("beforeend",'+JSON.stringify(answer+(history?'янтарь':'17')+'</p></div></div>')+'),250);'+
        '}},'+(history?1500:700)+');</script>');
    }
    if (address.origin==="https://id.yandex.ru") {
      if (!widget) return route.fulfill({status:302,headers:{location:"https://ya.ru/"}});
      return render('<button class="UserID-Account" aria-haspopup="true" aria-expanded="false" '+
        'onclick="this.setAttribute(\'aria-expanded\',\'true\');document.querySelector(\'iframe\').src=\'https://yandex.ru/user-id\'">ID</button>'+
        '<iframe class="UserWidget-Iframe"></iframe>');
    }
    if(address.origin==="https://yandex.ru" && address.pathname==="/user-id") {
      if (!widget) return route.fulfill({status:302,headers:{location:"https://ya.ru/"}});
      if (route.request().frame().parentFrame()) frameReads++;
      else if (useFrame) return route.fulfill({status:302,headers:{location:"https://id.yandex.ru/"}});
      else topReads++;
      const pic=login=>'<img data-testid="avatar" width="32" height="32" src="'+avatar(login)+'islands-large">';
      const item=login=>'<a class="UserItem" data-testid="user-item" target="_parent" href="https://passport.yandex.ru/passport?mode=embeddedauth&amp;action=change_default&amp;uid='+
        (users.indexOf(login)+1)+'">'+pic(login)+'<div>Same Name</div><div>'+login+'</div></a>';
      return render('<div data-testid="auth">'+pic(current)+'<span class="UserId-FirstLine">Same Name</span>'+
        '<span data-testid="user-login">+7 *** • '+current+'</span>'+users.filter(t=>t!==current).map(item).join("")+
        item("extra").replace("change_default","logout")+item("external").replace("passport.yandex.ru","example.org")+'</div>');
    }
    if (widget && address.origin==="https://passport.yandex.ru" && address.pathname==="/passport") {
      switches++;
      const login=users[Number(address.searchParams.get("uid"))-1];
      if(slowChange) await sleep(1750);
      if (allowChange && login) current=login;
      return route.fulfill({status:302,headers:{location:"https://ya.ru/"}});
    }
    if(widget && address.origin==="https://yandex.ru" && address.pathname==="/search/") {
      return render('<header><div class="HeaderUser_loggedIn"><span class="HeaderUser-Avatar">'+
        '<img class="UserPic-Image" src="'+avatar(marker||current)+'islands-large-double"></span></div></header>'+
        '<div class="serp-item"><a href="https://docs.python.org/"><h2>Python documentation</h2></a></div>');
    }
    if(address.origin!=="https://ya.ru"&&address.origin!=="https://yandex.ru")return route.abort();
    const target=address.searchParams.get("test");
    if(["first","second"].includes(target)){
      switches++;
      if(allowChange)current=target;
    }
    const markup=delayed ? '<div class="usermenu-portal"><a class="headline__personal-avatar" role="button" '+
      'aria-label="Профиль, вход выполнен" aria-haspopup="true" aria-expanded="false" href="https://passport.yandex.ru/" '+
      'onclick="event.preventDefault();this.setAttribute(\'aria-expanded\',\'true\');setTimeout(()=>document.querySelector(\'nav\').hidden=false,1300)">ID</a>'+
      '<nav role="menu" hidden>'+["second","first"].map(login=>'<a role="menuitem" aria-label="Яндекс ID" '+
        'href="https://ya.ru/?test='+login+'" aria-checked="'+(login===current)+'">'+login+'@example.org</a>').join("")+'</nav></div>' :
      '<header><button aria-haspopup="menu" data-login="'+current+'" onclick="document.querySelector(\'nav\').hidden=false">Яндекс ID</button></header>'+
      '<nav role="menu" hidden>'+["first","second"].map(login=>'<a href="https://ya.ru/?test='+login+'" data-login="'+login+'" aria-current="'+(login===current)+'">'+login+'</a>').join("")+'</nav>';
    return route.fulfill({contentType:"text/html",body:"<!doctype html><html><body>"+markup+"</body></html>"});
  });
  const worker=context.serviceWorkers()[0]||await context.waitForEvent("serviceworker",{timeout:9000});
  assert.equal(new URL(worker.url()).pathname,"/"+entry);
  if (cold) {
    assert.equal((await call("capabilities")).structuredContent.bridge.status,"bridge_unavailable");
    const response=await call("refresh_accounts");
    assert.equal(response.structuredContent.refresh_status,"ok");
    assert.equal((await call("capabilities")).structuredContent.bridge.status,"ready");
    console.log("The first refresh started the relay and connected to the extension");
  }
  const menu=await context.newPage();
  const lostMessages=process.argv.includes("--lost-messages");
  if(lostMessages){
    await menu.addInitScript(()=>{
      if(location.protocol!=="chrome-extension:")return;
      window.unanswered=0;
      chrome.runtime.sendMessage=()=>{window.unanswered++;return new Promise(()=>{});};
    });
  }
  menu.on("console",msg=>{if(msg.type()==="error")console.error("Page",msg.text().slice(0,200))});
  menu.on("requestfailed",req=>console.error("Resource",req.url().slice(0,90),req.failure()?.errorText));
  menu.on("pageerror",error=>console.error("Popup",error.message));
  await menu.goto(new URL("popup.html",worker.url()).href);
  menu.setDefaultTimeout(11000);
  await menu.waitForSelector("#dot[data-state=ready]",{timeout:17000}).catch(async error=>{
    const b=(await call("capabilities")).structuredContent.bridge;
    console.error("Worker",await menu.evaluate(async()=>[navigator.serviceWorker?.controller?.scriptURL,
      (await navigator.serviceWorker?.getRegistration())?.active?.scriptURL].map(url=>url&&new URL(url).pathname).join("/")));
    console.error("Popup",await menu.locator("#connection-text").innerText(),await menu.locator("#version").getAttribute("title"),
      "relay",b.status,b.connected_profiles,b.extension_version,b.profile_reader_version);
    throw error;
  });
  assert.equal(await menu.locator("#version").getAttribute("title"),"Меню "+manifest.version+" · Модуль Яндекс ID "+manifest.version);
  if(lostMessages)assert.ok(await menu.evaluate(()=>window.unanswered>0));
  const live=(await call("capabilities")).structuredContent.bridge;
  assert.equal(live.extension_version,manifest.version);
  assert.equal(live.profile_reader_version,manifest.version);
  if(upgrade){
    assert.equal(live.default_visibility,"hidden");
    assert.equal(await menu.locator("#notice").getAttribute("data-error"),"true");
    assert.equal(await menu.locator("#account-count").innerText(),"0");
    assert.equal(await menu.locator('[data-provider="yandex"]').getAttribute("aria-pressed"),"true");
    // The following tests exercise the explicit temporary-tab reader.
    await menu.evaluate(()=>chrome.storage.local.set({visibility:"visible"}));
    for(let n=0;n<20&&(await call("capabilities")).structuredContent.bridge.default_visibility!=="visible";n++)await sleep(250);
  }
  await menu.locator('[data-provider="yandex"]').press("Enter");
  await menu.getByRole("button",{name:"Обновить аккаунты Яндекс"}).press("Enter");
  const selected = async n => {
    try { await menu.waitForFunction(i=>document.querySelector("#selected-slot")?.textContent==="#"+i&&
      document.querySelectorAll(".account-button").length===2&&!document.querySelector("#refresh").disabled,n); }
    catch(error) {
      console.error("Expected slot",n,"active",current,"switches",switches,"created",created,"menu",await menu.locator("body").innerText());
      throw error;
    }
  };
  await selected(0);
  assert.equal(await menu.locator("#notice").getAttribute("data-error"),"false");
  assert.equal(switches,0);
  await menu.locator('.account-button[data-index="1"]').press("Enter");
  await selected(1);
  assert.equal(current,"second");
  assert.equal(switches,1);
  await menu.reload();
  await selected(1);
  console.log("Menu: refresh, choose second profile, re-open with stable slots");
  const status=async()=> (await call("capabilities")).structuredContent.bridge;
  for(let i=0;i<8&&(await status()).yandex_account!==1;i++)await sleep(450);
  assert.equal((await status()).yandex_account,1);
  const before=created;
  const unknown=await call("refresh_accounts",{yandex_account:9});
  assert.equal(unknown.structuredContent.status,"yandex_account_unavailable");
  assert.equal(before,created);
  const attempted=await call("search",{query:"test",mode:"web",visibility:"hidden",yandex_account:0});
  assert.equal(attempted.structuredContent.status,"yandex_switch_required");
  assert.equal(before,created);
  assert.equal(current,"second");
  const changed=await call("refresh_accounts",{yandex_account:0});
  assert.equal(changed.structuredContent.current_account,0);
  assert.equal(changed.structuredContent.refresh_status,"ok");
  assert.equal(switches,2);
  assert.match(changed.content[0].text,/Выбран Яндекс ID №0/u);
  assert.doesNotMatch(JSON.stringify(changed),/first|second/u);
  await selected(0);
  console.log("MCP: unknown slot and hidden mismatch rejected without tabs, explicit switch verified");
  allowChange=false;
  const declined=await call("refresh_accounts",{yandex_account:1});
  assert.equal(declined.structuredContent.refresh_status,"switch_required");
  assert.equal(declined.structuredContent.current_account,0);
  assert.equal(declined.isError,true);
  assert.equal(switches,3);
  assert.equal(current,"first");
  console.log("An unconfirmed change is reported once, never shown as successful");
  delayed=true;
  allowChange=true;
  const retry=await call("refresh_accounts");
  assert.equal(retry.structuredContent.refresh_status,"ok");
  assert.equal(retry.structuredContent.current_account,0);
  assert.equal(switches,3);
  const selectedPortal=await call("refresh_accounts",{yandex_account:1});
  assert.equal(selectedPortal.structuredContent.current_account,1);
  assert.equal(selectedPortal.structuredContent.refresh_status,"ok");
  assert.equal(switches,4);
  assert.doesNotMatch(JSON.stringify(selectedPortal),/first|second|example\.org/u);
  console.log("Delayed profile menu: active marker, stable numbers, one confirmed change");
  widget=true;
  const idPool=(await call("refresh_accounts")).structuredContent;
  assert.equal(idPool.refresh_status,"ok");
  assert.deepEqual([...idPool.accounts].sort(),[0,1,2]);
  assert.equal(idPool.current_account,1);
  await menu.waitForFunction(()=>document.querySelectorAll(".account-button").length===3);
  assert.equal(await menu.locator("#account-count").innerText(),"3");
  assert.equal(await menu.locator("#notice").innerText(),"");
  if(process.env.SEARCH_TEST_PREVIEW)await menu.screenshot({path:process.env.SEARCH_TEST_PREVIEW,fullPage:true});
  assert.doesNotMatch(JSON.stringify(idPool),/first|second|third|Same Name|yapic|uid=/u);
  assert.equal(switches,4);
  const loseParser = process.argv.includes("--lost-parser");
  if (loseParser) await worker.evaluate(() => {
    const send = chrome.runtime.sendMessage.bind(chrome.runtime);
    self.lostParserReplies = 0;
    chrome.runtime.sendMessage = (...args) => {
      if (args[0]?.target !== "search-offscreen") return send(...args);
      self.lostParserReplies++;
      return Promise.reject(new Error("Parser reply lost during upgrade"));
    };
  });
  const verify=async index=>{
    const pages=created;
    const packet=await call("search",{query:"Python",mode:"web",visibility:"hidden",yandex_account:index,limit:1});
    assert.equal(created,pages);
    assert.doesNotMatch(JSON.stringify(packet),/first-1|second-1|third-1|yapic|Same Name|uid=/u);
    const data=packet.structuredContent;
    console.log("Profile search",index,data.status,data.hidden_transport,data.results?.length,data.account_verified);
    return packet.structuredContent;
  };
  const firstProfile = await verify(1);
  assert.equal(firstProfile.account_verified,true);
  if (loseParser) {
    assert.equal(firstProfile.hidden_transport,"extension_fetch");
    assert.equal(await worker.evaluate(() => self.lostParserReplies),2);
    console.log("Lost both runtime replies: parsed the existing document in the worker");
  }
  assert.equal((await verify(2)).status,"yandex_switch_required");
  for (const index of [2,0,1]) {
    slowChange=index===2;
    const result=(await call("refresh_accounts",{yandex_account:index})).structuredContent;
    assert.equal(result.refresh_status,"ok");
    assert.equal(result.current_account,index);
    assert.equal(current,users[index]);
    assert.equal((await verify(index)).account_verified,true);
  }
  assert.equal(switches,7);
  marker="first";
  assert.equal((await verify(1)).status,"yandex_switch_required");
  marker="";
  duplicate=true;
  assert.equal((await call("refresh_accounts")).structuredContent.current_account,1);
  assert.notEqual((await verify(1)).account_verified,true);
  assert.equal(switches,7);
  console.log("Yandex ID reads",topReads,"standalone,",frameReads,"embedded");
  assert.ok(topReads>=8);
  assert.equal(frameReads,0);
  console.log("Main document: three distinct profiles, slow redirect, restore, marker mismatch, ambiguity and redaction");
  useFrame=true;
  duplicate=false;
  const framePool=(await call("refresh_accounts")).structuredContent;
  assert.equal(framePool.refresh_status,"ok");
  assert.equal(framePool.current_account,1);
  assert.deepEqual([...framePool.accounts].sort(),[0,1,2]);
  assert.ok(frameReads>0);
  assert.equal(switches,7);
  console.log("Embedded fallback preserved all three slots without extra activations");
  const hostID=await context.newPage();
  await hostID.goto("https://id.yandex.ru/");
  const initialPages=context.pages().map(p=>p.url()),base=created;
  for(const ix of [1,2,0,1]){
    slowChange=ix===2;
    const packet=await call("refresh_accounts",{yandex_account:ix,visibility:"hidden"});
    const data=packet.structuredContent;
    console.log("Embedded no-tab switch",ix,data.status,data.refresh_status,data.current_account,created-base);
    assert.equal(data.status,"ok");
    assert.equal(data.current_account,ix);
    assert.equal(data.visibility,"hidden");
    assert.deepEqual(data.tab_check,{created:0,new_tabs:0});
    assert.equal(current,users[ix]);
    assert.doesNotMatch(JSON.stringify(packet),/first|second|third|uid=|yapic/u);
    assert.deepEqual(context.pages().map(p=>p.url()),initialPages);
    assert.equal(await hostID.locator("iframe[id^=codex-id-]").count(),0);
    assert.equal((await verify(ix)).account_verified,true);
  }
  assert.equal(created,base);
  assert.equal(switches,10);
  await hostID.close();
  const noHost=(await call("refresh_accounts",{visibility:"hidden",yandex_account:0})).structuredContent;
  assert.notEqual(noHost.status,"ok");
  assert.equal(created,base);
  assert.equal(switches,10);
  console.log("Hidden profile cycle verified with no navigations or new tabs. Missing host refused.");
  assert.equal((await call("refresh_accounts",{visibility:"visible"})).structuredContent.current_account,1);
  if (!cold) {
    const ask=(query,conversation_id)=>call("search",{query,conversation_id,mode:"chat",visibility:"visible"});
    draft=true;
    assert.equal((await ask("test draft")).structuredContent.status,"chat_draft_present");
    assert.equal(submits,0);
    draft=false;
    const first=(await ask("Запомни янтарь, 8+9?")).structuredContent;
    assert.equal(first.answer,"17");
    assert.ok(first.conversation_id);
    const second=(await ask("Какое слово?",first.conversation_id)).structuredContent;
    assert.equal(second.conversation_id,first.conversation_id);
    assert.equal(second.answer,"янтарь");
    assert.equal(submits,2);
    assert.equal(buttonClicks,0);
    console.log("Alice: guarded draft, late initial and follow-up handlers, same conversation, exactly two submissions");
  }
  if (cold) {
    await context.close();
    context=null;
    for(let i=0;i<19;i++) {
      if ((await call("capabilities")).structuredContent.bridge.status==="bridge_unavailable") break;
      await sleep(5000);
    }
    assert.equal((await call("capabilities")).structuredContent.bridge.status,"bridge_unavailable");
    console.log("The on-demand relay stopped after the browser disconnected");
  }
} finally {
  await context?.close();
  for(const proc of [server,relay])if(proc&&proc.exitCode===null)proc.kill();
  await rm(session,{recursive:true,force:true,maxRetries:3});
}
