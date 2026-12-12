// Isolated Chromium on controlled pages. No user login, profile, or live search is used.
// Run with Node.js 24 from a directory with Playwright and its Chromium installed.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { cp, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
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
const env = { ...process.env, CODEX_SEARCH_PORT: port };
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
  context=await chromium.launchPersistentContext(join(session,"profile"),{
    channel:"chromium",headless:true,viewport:{width:360,height:600},
    args:["--disable-extensions-except="+ext,"--load-extension="+ext,"--disable-background-networking",
      "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"],
  });
  let current="first", switches=0, created=0, allowChange=true, delayed=false;
  context.on("page",()=>{created++});
  await context.route(/^https:\/\//,route=>{
    const address=new URL(route.request().url());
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
  if (cold) {
    assert.equal((await call("capabilities")).structuredContent.bridge.status,"bridge_unavailable");
    const response=await call("refresh_accounts");
    assert.equal(response.structuredContent.refresh_status,"ok");
    assert.equal((await call("capabilities")).structuredContent.bridge.status,"ready");
    console.log("The first refresh started the relay and connected to the extension");
  }
  const menu=await context.newPage();
  await menu.goto(new URL("popup.html",worker.url()).href);
  menu.setDefaultTimeout(11000);
  await menu.waitForSelector("#dot[data-state=ready]");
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
