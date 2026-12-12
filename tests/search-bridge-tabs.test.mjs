import assert from "node:assert/strict";
import { test } from "node:test";
import { tabOperations } from "../plugins/google-search/extension/tab-operations.mjs";
import { bridgeJob } from "../plugins/google-search/bridge-contract.mjs";
import { parsePage } from "../plugins/google-search/direct.mjs";
import { parsePatents, patentRequest } from "../plugins/google-search/extension/patents.mjs";
import { cleanModeAnswer, refineQuery, selectImages, selectDocuments, excludeShoppingHelp, selectYandexPlaces, selectYandexOverview } from "../plugins/google-search/search-mcp.mjs";
import { googleAIOutput } from "../plugins/google-search/ai-mode.mjs";
import { searchReport } from "../plugins/google-search/report.mjs";
import { chatTarget, saveConversation } from "../plugins/google-search/extension/assistant.mjs";
import { localEndpoint } from "../plugins/google-search/bridge-contract.mjs";
import { resolveProfiles, refreshYandexAccounts } from "../plugins/google-search/extension/yandex-accounts.mjs";
import { boundedRead, readPatentTab } from "../plugins/google-search/extension/hidden-search.mjs";

const activeOnly = new Error("extension-created tabs must be active");
const scenario = {
  failure: null,
  calls: [],
};
globalThis.chrome = {
  alarms: { create: () => {}, onAlarm: { addListener: () => {} } },
  runtime: {
    onStartup: { addListener: () => {} },
    onInstalled: { addListener: () => {} },
    onMessage: { addListener: () => {} },
  },
  storage: {
    onChanged: { addListener: () => {} },
    local: { get: async () => { throw new Error("Background polling is outside these tab tests"); } },
  },
  tabs: { create: async ({ active }) => {
    scenario.calls.push(active);
    if (!active && scenario.failure) throw scenario.failure;
    return { id: 1, active };
  } },
};

const url = "https://www.google.com/search?q=Python";
const { openSearchTab, search } = await import("../plugins/google-search/extension/worker.mjs");
const { watchTabs } = await import("../plugins/google-search/extension/hidden-search.mjs");

test("An unanswered Yandex tab request releases the queue and cleans up only its own late tab", async t => {
  const prior = {tabs:chrome.tabs,scripting:chrome.scripting,local:chrome.storage.local};
  t.after(()=>{chrome.tabs=prior.tabs; chrome.scripting=prior.scripting; chrome.storage.local=prior.local;});
  const accounts = [{login:"first",index:0},{login:"second",index:1}];
  const storage = {yandexAccounts:accounts,yandexAccount:0};
  chrome.storage.local = {get:async()=>storage,set:async values=>Object.assign(storage,values)};
  const page = "https://yandex.ru/user-id";
  let creates=0, scripts=0, late, current;
  const removed=[];
  chrome.scripting = {executeScript:async()=>{scripts++;}};
  chrome.tabs = {create:()=>{ creates++; return new Promise(resolve=>{late=resolve;}); },
    get:async()=>({url:current}),remove:async id=>removed.push(id)};
  for (const [id,address] of [[15,page],[16,"https://ya.ru/"]]) {
    current=address;
    await refreshYandexAccounts(1,tabOperations(45));
    assert.notEqual(storage.yandexRefreshStatus,"pending");
    assert.equal(storage.yandexAccount,null);
    assert.deepEqual(storage.yandexAccounts,accounts);
    late({id});
    await new Promise(resolve=>setImmediate(resolve));
  }
  assert.equal(creates,2);
  assert.equal(scripts,0);
  assert.deepEqual(removed,[15]);
  chrome.tabs.create=async()=>({id:21});
  chrome.tabs.get=async()=>({url:page,status:"complete"});
  chrome.scripting.executeScript=async()=>[{result:{current:"first",accounts}}];
  await refreshYandexAccounts();
  assert.equal(storage.yandexAccount,0);
  assert.equal(storage.yandexRefreshStatus,"ok");
  assert.deepEqual(removed,[15,21]);
});

test("An uncertain Yandex activation never triggers another click or a stale success", async t => {
  const prior = {tabs:chrome.tabs,scripting:chrome.scripting,local:chrome.storage.local};
  t.after(()=>{chrome.tabs=prior.tabs; chrome.scripting=prior.scripting; chrome.storage.local=prior.local;});
  const accounts=[{login:"first",index:0},{login:"second",index:1}];
  const storage={yandexAccounts:accounts,yandexAccount:0};
  const removed=[];
  let activations=0,late,updates=0;
  chrome.storage.local={get:async()=>storage,set:async values=>Object.assign(storage,values)};
  chrome.tabs={create:async()=>({id:77}),get:async()=>({url:"https://yandex.ru/user-id",status:"complete"}),
    update:async()=>{updates++;},remove:async id=>removed.push(id)};
  chrome.scripting={executeScript:async ({args})=>{
    if(!args[0])return [{result:{accounts,current:"first"}}];
    activations++;
    return new Promise(resolve=>{late=resolve;});
  }};
  await refreshYandexAccounts(1,tabOperations(1350));
  assert.equal(activations,1);
  assert.equal(storage.yandexRefreshStatus,"failed");
  assert.equal(storage.yandexAccount,null);
  late([{result:{accounts,current:"second"}}]);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(activations,1);
  assert.equal(updates,0);
  assert.equal(storage.yandexAccount,null);
  assert.deepEqual(removed,[77]);
});

test("a suspended document cannot indefinitely block later requests", async () => {
  await assert.rejects(boundedRead(new Promise(()=>{}),25),/render_timeout/);
  assert.equal(await boundedRead(Promise.resolve("ready"),100),"ready");
});

test("a lost parser response after upgrade reuses HTML exactly once, with no second navigation", async t => {
  const prior={tabs:chrome.tabs,scripting:chrome.scripting,runtime:chrome.runtime,offscreen:chrome.offscreen};
  const get=chrome.storage.local.get;
  t.after(()=>{Object.assign(chrome,prior);chrome.storage.local.get=get;});
  let fetches=0,parses=0,closes=0;
  chrome.storage.local.get=async()=>({});
  chrome.tabs={query:async()=>[{id:6}]};
  const page="https://yandex.ru/search/?text=Python";
  chrome.scripting={executeScript:async()=>{fetches++;return [{result:{address:page,html:"<p>Python</p>"}}]}};
  chrome.runtime={getURL:x=>"chrome-extension://test/"+x,getManifest:()=>({version:"1.8.0"}),getContexts:async()=>[],
    sendMessage:async msg=>{
      assert.equal(msg.html,"<p>Python</p>");
      if(++parses===1)throw Error("receiving end does not exist");
      return {status:"ok",results:[{url:"https://docs.python.org/"}]};
    }};
  chrome.offscreen={createDocument:async()=>{},closeDocument:async()=>{closes++}};
  const r=await search({provider:"yandex-search",mode:"web",visibility:"hidden",url:page,limit:1});
  assert.equal(r.status,"ok");
  assert.deepEqual([fetches,parses,closes],[1,2,1]);
});

test("regular Chromium still uses an inactive tab", async () => {
  Object.assign(scenario, { failure: null, calls: [] });
  assert.equal((await openSearchTab(url)).active, false);
  assert.deepEqual(scenario.calls, [false]);
});

test("strict hidden search reads results through an existing tab without creating one", async () => {
  Object.assign(scenario, { failure: activeOnly, calls: [] });
  const yandex = "https://yandex.ru/search/?text=Python";
  chrome.storage.local.get = async () => ({});
  const original = { id: 8, url: "https://yandex.ru/" };
  const listeners = new Set();
  chrome.tabs.query = async () => [original];
  chrome.tabs.onCreated = { addListener: listener => listeners.add(listener),
    removeListener: listener => listeners.delete(listener) };
  const calls = [];
  chrome.scripting = { async executeScript({ target, func, args }) {
    calls.push(func.name);
    assert.equal(target.tabId, original.id);
    if (func.name === "loadDocument") return [{ result: { html: "<html></html>", address: args[0] } }];
    return [{ result: { status: "ok", location: yandex, results: [{ url: "https://www.python.org/" }] } }];
  } };
  const actual = await search({ provider: "yandex-search", mode: "web", url: yandex, visibility: "hidden", limit: 1 });
  assert.deepEqual(actual, { status: "ok", visibility: "hidden", hidden_transport: "existing_tab",
    results: [{ url: "https://www.python.org/" }], tab_check: { created: 0, new_tabs: 0 } });
  assert.deepEqual(calls, ["loadDocument", "extractResults"]);
  assert.deepEqual(scenario.calls, []);
  assert.equal(listeners.size, 0);
  const automatic = await search({ provider: "yandex-search", mode: "web", url: yandex, visibility: "auto", limit: 1 });
  assert.deepEqual(automatic, actual);
  assert.deepEqual(scenario.calls, []);
  const transient = await watchTabs(async () => {
    for (const listener of listeners) listener({ id: 9 });
    return {};
  });
  assert.deepEqual(transient.tab_check, { created: 1, new_tabs: 0 });
});

test("the account refresh tab can be active when inactive tabs are denied", async () => {
  Object.assign(scenario, { failure: activeOnly, calls: [] });
  assert.equal((await openSearchTab(url)).active, true);
  assert.deepEqual(scenario.calls, [false, true]);
});

test("visible requests and automatic AI Mode open an active tab", async () => {
  Object.assign(scenario, { failure: activeOnly, calls: [] });
  assert.equal((await openSearchTab(url, "visible")).active, true);
  assert.equal((await openSearchTab(url, "auto", true)).active, true);
  assert.deepEqual(scenario.calls, [true, true]);
});

test("other tab creation failures cannot activate a tab", async () => {
  const failure = new Error("tab creation denied by browser policy");
  Object.assign(scenario, { failure, calls: [] });
  await assert.rejects(() => openSearchTab(url), failure);
  assert.deepEqual(scenario.calls, [false]);
});

test("the relay scopes visibility and account selection to valid search jobs", () => {
  const google = { provider: "google-search", mode: "web", url, limit: 2 };
  const yandex = { provider: "yandex-search", mode: "web", url: "https://yandex.ru/search/?text=Python", limit: 2 };
  assert.equal(bridgeJob({ ...google, visibility: "hidden", google_account: 2 }), true);
  assert.equal(bridgeJob({ ...google, visibility: "invisible" }), false);
  assert.equal(bridgeJob({ ...google, google_account: 12 }), false);
  assert.equal(bridgeJob({ ...yandex, visibility: "visible", google_account: 0 }), false);
  assert.equal(bridgeJob({ ...google, yandex_account: 1 }), false);
  assert.equal(bridgeJob({ ...yandex, yandex_account: 1 }), true);
  assert.equal(bridgeJob({ ...yandex, visibility: "direct" }), false);
});

test("Yandex ad redirects cannot occupy the organic result limit", () => {
  const page = '<div class="serp-item"><a href="https://yabs.yandex.ru/count/ad"><h2>Промо</h2></a></div>' +
    '<div class="serp-item"><a href="https://docs.python.org/"><h2>Документация</h2></a></div>';
  const result = parsePage("web", 1, page, "https://yandex.ru/search/?text=Python");
  assert.equal(result.results[0].url, "https://docs.python.org/");
});

test("settings only permit a loopback bridge and valid port", () => {
  assert.equal(localEndpoint("http://127.0.0.1:15552/"), "http://127.0.0.1:15552");
  for (const address of ["https://example.test", "http://127.0.0.1:65536", "http://127.0.0.1:3000/path"]) {
    assert.equal(localEndpoint(address), null);
  }
});

test("chat cannot send a prompt to a substituted origin or URL", () => {
  const job = { provider: "google-search", mode: "chat", url: "https://gemini.google.com/app", prompt: "test", limit: 1 };
  assert.equal(bridgeJob(job), true);
  assert.equal(bridgeJob({ ...job, url: "https://gemini.google.com/app?redirect=example.test" }), false);
  assert.equal(bridgeJob({ ...job, url: "https://alice.yandex.ru/" }), false);
  assert.equal(bridgeJob({ ...job, prompt: "" }), false);
});

test("AI Mode keeps the actual answer but removes Google's paired clipboard and feedback notices", () => {
  const part="Скопировано в буфер обменаНе удалось скопировать данные в буфер обмена.";
  for (const answer of ["19", "Скопировано в буфер обмена", "Что значит «"+part+"»?"]) {
    assert.equal(cleanModeAnswer(answer),answer);
    assert.equal(cleanModeAnswer(answer+" "+part+" Повторите попытку позже. Копия этого чата будет добавлена в ваш отзыв."),answer);
  }
});

test("Google AI citations exclude service links and deduplicate text fragments", () => {
  const page = '<main data-subtree="aimc"><div data-container-id="main-col"><span data-snt></span>' +
    '<p>Sunlight is scattered by molecules in the atmosphere.</p><p>Short wavelengths scatter much more strongly, making the sky appear blue.</p>' +
    '</div><a href="https://policies.google.com/privacy">Privacy</a>' +
    '<a href="https://example.org/sky#:~:text=sky" aria-label="Source"></a>' +
    '<a href="https://example.org/sky">Duplicate</a></main>';
  const result = parsePage("ai_mode", 3, page, "https://www.google.com/search?q=sky&udm=50");
  assert.equal(result.status, "ok");
  assert.match(result.answer, /atmosphere\. Short/u);
  assert.deepEqual(result.results, [{ title: "Source", url: "https://example.org/sky" }]);
});

test("Patents accepts a real record path and rejects placeholder links", () => {
  const item = path => '<search-result-item><state-modifier data-result="' + path +
    '"><a href="#"><h3>Solar cells</h3></a></state-modifier></search-result-item>';
  const result = parsePage("patents", 2, item("patent/../redirect") + item("patent/US9287431B2/en"),
    "https://patents.google.com/?q=solar+cells");
  assert.deepEqual(result.results, [{ title: "Solar cells", url: "https://patents.google.com/patent/US9287431B2/en", publication_number:"US9287431B2" }]);
});

test("Maps needs a resolved place, title and address for a single card", () => {
  const place = '<main><h1 class="DUwDvf">Музей</h1><button data-item-id="address">Москва</button></main>';
  assert.equal(parsePage("maps", 2, place, "https://www.google.com/maps/search/?query=Moscow").results.length, 0);
  const url = "https://www.google.com/maps/place/Museum/";
  assert.deepEqual(parsePage("maps", 2, place, url).results, [{ title: "Музей", snippet: "Москва", url }]);
});

test("Yandex Maps counts organizations before limiting, never reviews, photos, prices or a second link to the same ID", () => {
  const info={status:"ok",visibility:"hidden",tab_check:{created:0,new_tabs:0}};
  const first={url:"https://yandex.ru/maps/org/muzey_moskvy/1012072929/",title:"Музей Москвы"};
  const next={url:"https://yandex.ru/maps/org/zilart/27965543787/?ll=37,55",title:"Зиларт"};
  const actions=["reviews","gallery","prices"].map(path=>({url:first.url+path+"/",title:path}));
  const data={...info,results:[...actions,first,{url:"https://yandex.ru/maps/org/1012072929/",title:first.title},
    {...next,url:"https://example.org/maps/org/1/"},next]};
  assert.deepEqual(selectYandexPlaces(data,2),{...info,results:[first,next]});
  assert.deepEqual(selectYandexPlaces(data,1).results,[first]);
  assert.equal(selectYandexPlaces({...info,results:actions},3).status,"layout_unrecognized");
  assert.equal(selectYandexPlaces({status:"blocked",results:[]},1).status,"blocked");
});

test("saved HTML does not disclose the Google account marker", () => {
  const html = '<button aria-label="Google Account: A (test@example.org)"></button>' +
    '<main><a href="https://docs.python.org/"><h3>Python</h3></a></main>';
  const value = parsePage("web", 1, html, "https://www.google.com/search?q=Python");
  assert.equal(value.status, "ok");
  assert.equal(JSON.stringify(value).includes("test@example.org"), false);
});

test("Google Patents pins the public results endpoint, page, actor and query", () => {
  const uri = patentRequest("https://patents.google.com/?q=C%2B%2B+%26+logic&num=100&page=1&inventor=Jane&authuser=2");
  const target = new URL(uri);
  assert.equal(target.origin + target.pathname, "https://patents.google.com/xhr/query");
  const filter = new URLSearchParams(target.searchParams.get("url"));
  assert.equal(filter.get("page"), "1");
  assert.equal(filter.get("q"), "C++ & logic");
  assert.equal(filter.get("num"), "20");
  assert.equal(filter.get("inventor"), "Jane");
  assert.equal(target.searchParams.get("authuser"), "2");
  assert.throws(() => patentRequest("https://example.com/?q=solar"), TypeError);
});

test("Patent results reject an unrelated page, mismatched publication ID and absolute URLs", () => {
  const row = { id: "patent/US9287431B2/en", patent: { title: "<b>Solar</b> &amp; light",
    publication_number: "US9287431B2", publication_date: "2016-03-15" } };
  const body = JSON.stringify({ results: { total_num_results: 40, total_num_pages: 2, num_page: 1,
    cluster: [{ result: [{ ...row, id: "https://example.com/patent/US9287431B2/en" },
      { ...row, id: "patent/US123B1/en" }, row, row] }] } });
  assert.deepEqual(parsePatents(body, 3, 1).results, [{ url: "https://patents.google.com/patent/US9287431B2/en",
    title: "Solar & light", publication_number: "US9287431B2", publication_date: "2016-03-15" }]);
  assert.equal(parsePatents(body, 3, 0).status, "layout_unrecognized");
  assert.equal(parsePatents("<html>check</html>", 1, 0).status, "layout_unrecognized");
  assert.equal(parsePatents(body, 3, 2).status, "no_results");
});

test("Yandex date interval is exclusive at both ends, including leap day", () => {
  const query = { query: "test", mode: "web", after: "2024-02-28", before: "2024-03-01", any_of: ["doc", "notes"] };
  assert.equal(refineQuery(query, "yandex"), 'test ("doc" | "notes") date:20240229');
  assert.equal(refineQuery(query, "google"), 'test ("doc" OR "notes") after:2024-02-28 before:2024-03-01');
  assert.throws(() => refineQuery({ ...query, before: "2024-02-29" }, "yandex"), TypeError);
  assert.throws(() => refineQuery({ ...query, mode: "chat" }, "google"), TypeError);
});

test("The direct parser identifies a Google JavaScript gate, never reports a search result", () => {
  const response = parsePage("web", 2, '<main><noscript><a href="/httpservice/retry/enablejs">Enable JavaScript</a></noscript></main>',
    "https://www.google.com/search?q=Python");
  assert.equal(response.status, "javascript_required");
  assert.deepEqual(response.results, []);
});

test("chat continuation cannot follow a slot after its profile has changed", async () => {
  const memory = {};
  chrome.storage.session = { async get(key) { return { [key]: memory[key] }; },
    async set(entries) { Object.assign(memory, entries); } };
  const request = { provider: "yandex-search", url: "https://alice.yandex.ru/" };
  const id = await saveConversation(request, 1, "https://alice.yandex.ru/chat/example/?from=test", "first");
  const next = { ...request, conversation_id:id };
  assert.equal((await chatTarget(next, 1, "first")).href, "https://alice.yandex.ru/chat/example/");
  assert.equal(await chatTarget(next, 1, "second"), null);
  assert.equal(await chatTarget(next, 2, "first"), null);
  assert.equal(await chatTarget({ ...next, provider:"google-search" }, 1, "first"), null);
  memory["chat:" + id].expires = Date.now() - 1;
  assert.equal(await chatTarget(next, 1, "first"), null);
});

test("AI Mode keeps private thread parameters in session storage and binds mode, provider, profile and expiry", async t => {
  const prior = chrome.storage.session, data = {};
  t.after(()=>{chrome.storage.session = prior;});
  chrome.storage.session = { get:async k=>({[k]:data[k]}), set:async v=>Object.assign(data,v) };
  const ai = {provider:"google-search",mode:"ai_mode",url:url+"&udm=50",limit:1};
  assert.equal(await saveConversation(ai,0,ai.url,"a"),undefined);
  const old = ai.url+"&mtid=first&mstk=private";
  const id = await saveConversation(ai,0,old,"a");
  const next = {...ai,conversation_id:id};
  assert.ok(bridgeJob(next));
  assert.equal(bridgeJob({...next,prompt:"injected"}),false);
  assert.equal(bridgeJob({...next,conversation_id:"-".repeat(36)}),false);
  assert.equal(bridgeJob({...next,mode:"web",url}),false);
  assert.equal((await chatTarget(next,0,"a")).href,old);
  assert.equal(await chatTarget(next,0,"b"),null);
  assert.equal(await chatTarget({...next,mode:"chat"},0,"a"),null);
  assert.equal(await saveConversation(next,0,old+"2","a"),id);
  assert.equal((await chatTarget(next,0,"a")).href,old+"2");
  data["chat:"+id].expires = Date.now()-1;
  assert.equal(await chatTarget(next,0,"a"),null);
});

test("a one-character answer is accepted only from a completed response", () => {
  const html = '<div data-subtree="aimc"><div data-container-id="main-col">7<span data-snt>Toolbar</span></div></div>';
  assert.equal(parsePage("ai_mode",2,html,url+"&udm=50").answer,"7");
  assert.notEqual(parsePage("ai_mode",2,html.replace("data-snt","data-incomplete"),url+"&udm=50").status,"ok");
});

test("Yandex retries a failed chooser document once without a duplicate activation or challenge retry", async t => {
  const prior = {tabs:chrome.tabs,scripting:chrome.scripting,local:chrome.storage.local};
  t.after(()=>{chrome.tabs=prior.tabs; chrome.scripting=prior.scripting; chrome.storage.local=prior.local;});
  const storage = {yandexAccounts:[{login:"first",index:0},{login:"second",index:1}]};
  const page = "https://yandex.ru/user-id";
  let updates=0, activations=0, blocked=false;
  chrome.storage.local = {get:async()=>storage,set:async values=>Object.assign(storage,values)};
  chrome.tabs = {create:async()=>({id:9}),get:async()=>({url:page,status:"complete"}),
    update:async (id,{url})=>{assert.equal(id,9);assert.equal(url,page);updates++;return {id};},
    remove:async id=>assert.equal(id,9)};
  chrome.scripting = {executeScript:async ({args})=>{
    if (args[0]) activations++;
    if (blocked) return [{result:{reason:"blocked"}}];
    if (!updates) throw Error("Frame is showing error page");
    return [{result:{accounts:storage.yandexAccounts,current:"first"}}];
  }};
  await refreshYandexAccounts(0);
  assert.equal(storage.yandexRefreshStatus,"ok");
  assert.equal(storage.yandexAccount,0);
  assert.equal(updates,1);
  blocked=true;
  await refreshYandexAccounts(1);
  assert.equal(storage.yandexRefreshStatus,"blocked");
  assert.equal(storage.yandexAccount,null);
  assert.equal(updates,1);
  assert.equal(activations,0);
});

test("scope mismatches cannot deliver results from another signed-in Google account", async () => {
  chrome.storage.local.get = async () => ({ googleAccounts:[{index:2,email:"first@example.test"}],googleAccount:2 });
  chrome.tabs.query = async () => [{ id: 8, url:"https://www.google.com/" }];
  const job = { provider:"google-search", mode:"web", url, visibility:"hidden", limit:1 };
  for (const localProfile of ["second@example.test", "first@example.test", undefined]) {
    chrome.scripting.executeScript = async ({func,args}) => {
      if (func.name === "loadDocument") {
        assert.equal(new URL(args[0]).searchParams.get("authuser"), "2");
        return [{result:{ html:"<main></main>",address:args[0] }}];
      }
      return [{result:{ status:"ok",location:url,localProfile,results:[{url:"https://docs.python.org/"}] }}];
    };
    const output = await search(job);
    assert.equal(JSON.stringify(output).includes("@example.test"),false);
    assert.equal(output.account_verified,localProfile === "first@example.test" ? true : undefined);
    if (localProfile === "second@example.test") {
      assert.equal(output.status,"google_account_mismatch");
      assert.deepEqual(output.results,[]);
    } else assert.equal(output.status,"ok");
  }
});

test("Yandex image selection checks the original pathname before applying the limit", () => {
  const rows = [
    { image_url:"https://cdn.thenewstack.io/media/2025/07/d50ab062-rubaitul-azad-zipfteu-r8k-unsplash.jpg?format=.png" },
    { thumbnail_url:"https://example.org/thumbnail.png" },
    { image_url:"https://example.org/wrong.png", width:620, height:800 },
    { image_url:"https://pythonru.com/wp-content/uploads/2018/12/vvedenie-v-python.png", width:1200, height:900 },
    { image_url:"https://example.org/other.PNG?v=1" },
  ];
  const args = { mode:"images", file_type:"png", image_orientation:"horizontal", limit:1 };
  const matched = selectImages({status:"ok",results:rows}, args);
  assert.deepEqual(matched.results,[rows[3]]);
  assert.equal(matched.orientation_verified,true);
  assert.equal(matched.format_check,"original_url_extension");
  const unknown = selectImages({status:"ok",results:rows.slice(4)},args);
  assert.equal(unknown.orientation_verified,false);
  const rejected = selectImages({status:"ok",results:rows.slice(0,3)},args);
  assert.equal(rejected.status,"filter_unconfirmed");
  assert.deepEqual(rejected.results,[]);
  assert.equal(selectImages({status:"blocked",results:[]},args).status,"blocked");
  assert.equal(selectImages({status:"ok",results:rows},{...args,file_type:"jpeg"}).results[0],rows[0]);
});

test("A Google Shopping help page cannot count as a product", () => {
  const support = {url:"https://support.google.com/googleshopping/answer/9128904"};
  const offer = {url:"https://example.org/catalog/product"};
  assert.equal(excludeShoppingHelp({status:"ok",results:[support]}).status,"shopping_unavailable");
  assert.deepEqual(excludeShoppingHelp({status:"ok",results:[support,offer]}).results,[offer]);
});

test("Check the document address and heading before limiting hits", () => {
  const rows = [
    {title:"The Python Language Reference",url:"https://docs.python.org/3/reference/index.html"},
    {title:"Python Tutorial",url:"https://docs.python.org.example.com/3/tutorial/"},
    {title:"Python introduction",url:"https://docs.python.org/3/tutorial/intro.html"},
    {title:"THE PYTHON TUTORIAL",url:"https://docs.python.org/3/tutorial/index.html"},
  ];
  const output={status:"ok",results:rows};
  const args={mode:"web",limit:1,site:"python.org",in_url:"tutorial",title:"Python tutorial"};
  assert.deepEqual(selectDocuments(output,args).results,[rows[3]]);
  assert.deepEqual(selectDocuments(output,{mode:"web",limit:2,url_prefix:"docs.python.org/3/tutorial/"}).results,rows.slice(2));
  assert.equal(selectDocuments(output,{mode:"web",limit:3,host:"python.org"}).status,"document_filter_unconfirmed");
  assert.equal(selectDocuments(output,{mode:"web",limit:3,domain:"com"}).results.length,1);
  assert.deepEqual(selectDocuments({status:"ok",results:[{source_url:"https://docs.python.org/"}]},
    {mode:"web",in_url:"docs",limit:1}).results,[]);
  assert.equal(selectDocuments(output,{mode:"web",exact:"not shown in snippet"}),output);
  assert.equal(selectDocuments({status:"blocked",results:[]},args).status,"blocked");
});

test("Scholar filters the byline, not a publisher or another person's surname", () => {
  const rows = ["P Nelson - Vaswani Journal, 2021","A Vaswanian - TACL, 2021","A Vaswani - TACL",
    "A Vaswani - TACL, 2019","A Roy, M Saffar, A Vaswani, D Grangier - Transactions …, 2021 - direct.mit.edu"]
    .map(authors=>({authors,title:"Sparse attention"}));
  const args = {mode:"scholar",author:"Vaswani",year_from:2021,year_to:2021,limit:2,title:"attention"};
  const out=selectDocuments({status:"ok",results:rows},args);
  assert.deepEqual(out.results,[rows.at(-1)]);
  assert.deepEqual(out.document_checks,["title","author","year"]);
  assert.equal(selectDocuments({status:"ok",results:rows},{...args,author:"A.*"}).results.length,0);
  assert.equal(selectDocuments({status:"ok",results:rows},{...args,year_from:2022,year_to:2024}).status,"document_filter_unconfirmed");
});

test("Required words remain conjunctive and reports do not claim to have read whole pages", () => {
  const rows=[
    {title:"Python",snippet:"Утверждение в программировании — оператор."},
    {title:"Python",snippet:"Языки метапрограммирования."},
    {title:"CPython",snippet:"Язык программирования."},
    {title:"Python — Википедия",snippet:"Язык программирования общего назначения."},
  ];
  const criteria={mode:"web",limit:1,word_forms:["программирования"],required_words:["python"]};
  const match=selectDocuments({status:"ok",results:rows},criteria);
  assert.deepEqual(match.results,[rows.at(-1)]);
  assert.deepEqual(match.document_checks,["words"]);
  assert.equal(selectDocuments({status:"ok",results:rows.slice(0,3)},criteria).status,"document_filter_unconfirmed");
  const report=searchReport("search","yandex-search",{word_forms:["реки","моря"],required_words:["парк","сад"]},
    {status:"ok",mode:"web",results:[{title:"Природа",url:"https://example.org/"}]});
  assert.match(report,/реки, моря/);
  assert.match(report,/парк, сад/);
  assert.match(report,/Полный текст страниц не проверялся/);
});

test("AI Mode through ImageGen strips highlights, internal links and duplicate citations", () => {
  const response = googleAIOutput({markdown:"Небо голу \\[Начало выделения\\] бое \\[Конец выделения\\] .[](https://example.org/sky)",
    citations:["https://policies.google.com/privacy","https://example.org/sky#:~:text=test","javascript:void(0)"]},3);
  assert.equal(response.answer,"Небо голубое.");
  assert.deepEqual(response.results,[{title:"example.org",url:"https://example.org/sky"}]);
  assert.equal(googleAIOutput({error:"thread_expired"},2).status,"conversation_unavailable");
});

test("Google video duration is scoped to one player and does not pick timestamps from chapters", () => {
  const tile=(key,len,title="Same title")=>'<div class="WVV5ke"><a href="https://video.example/'+key+'"><h3>Same title</h3></a>'+
    '<div role="button" aria-label="Video '+title+' by Instructor. Play on Google. '+len+'"><span>'+len+'</span></div>'+
    '<span>00:00:11</span><span>6:31:42</span></div>';
  const page='<html><body><main>'+tile("a","2:02:21")+tile("b","6:14:07")+tile("c","30:42")+
    tile("d","4:62")+tile("e","03:15","Other title")+'</main></body></html>';
  const result=parsePage("videos",5,page,"https://www.google.com/search?q=Python&udm=7");
  assert.deepEqual(result.results.map(r=>r.duration),["2:02:21","6:14:07","30:42",undefined,undefined]);
  const display=searchReport("search","google-search",{video_duration:"long"},{...result,mode:"videos"});
  assert.ok(display.includes("2:02:21")&&display.includes("время не указано"));
});

test("Lens keeps the site separate from a title even in a document without layout", () => {
  const page='<html><body><main><div data-lpage="https://timeweb.com/article"><img alt="">'+
    '<div>Timeweb</div><div>Как установить <b>Py</b>thon</div></div>'+
    '<div data-lpage="https://example.org/article"><img alt=""><div>Источник</div>'+
    '<h3>Заголовок</h3></div></main></body></html>';
  const result=parsePage("lens",2,page,"https://www.google.com/search?udm=26&q=Python");
  assert.deepEqual(result.results.map(r=>r.title),["Timeweb Как установить Python","Заголовок"]);
});

test("Google image cards distinguish sources, lazy previews and real originals", () => {
  const page='<html><body><main><div data-docid="p" data-lpage="https://example.org/p">'+
    '<img src="data:image/gif;base64,abc"><img alt="Preview" src="data:image/jpeg;base64,abc" data-src="https://encrypted-tbn0.gstatic.com/images?q=sample"></div>'+
    '<div data-docid="x" data-lpage="https://example.org/y"><img alt="Source only" src="data:image/jpeg;base64,x"></div>'+
    '<div data-docid="f" data-lpage="https://example.org/f" data-iurl="https://example.org/logo.png"><img alt="Full"></div></main></body></html>';
  const result=parsePage("images",3,page,"https://www.google.com/search?q=Python&udm=2");
  assert.equal(result.results[0].thumbnail_url,"https://encrypted-tbn0.gstatic.com/images?q=sample");
  assert.equal(result.results[0].image_url,undefined);
  assert.equal(result.results[1].thumbnail_url,undefined);
  assert.equal(result.results[2].image_url,"https://example.org/logo.png");
  const display=searchReport("search","google-search",{},{...result,mode:"images"});
  assert.match(display,/Превью/);
  assert.match(display,/только ссылка на страницу/);
  assert.equal(display.split("Оригинал").length,2);
  assert.doesNotMatch(display,/data:image/);
});

test("Yandex overview keeps adjacent source labels separate even with a single requested link", () => {
  const results = [
    {title:"science.mail.ru",url:"https://science.mail.ru/article"},
    {title:"rbc.ru",url:"https://www.rbc.ru/story"},
    {title:"ru.wikipedia.org*",url:"https://ru.wikipedia.org/wiki/Test"},
  ];
  const input = {status:"ok",results,mode:"ai_overview",
    answer:"Про свет. science.mail.rurbc.ru Про волны. science.mail.ruru.wikipedia.org*"};
  const out = selectYandexOverview(input, 1);
  assert.equal(out.answer, "Про свет. (science.mail.ru, rbc.ru)\n\nПро волны. (science.mail.ru, ru.wikipedia.org*)");
  assert.deepEqual(out.results, results.slice(0, 1));
  assert.match(searchReport("search","yandex-search",{},out), /science\.mail\.ru, rbc\.ru/u);
  assert.equal(input.results.length,3);
});

test("Yandex source labels never rewrite URLs, unknown tokens, single domains or failure messages", () => {
  const results = [
    {title:"a.ru",url:"https://a.ru"}, {title:"b.ru",url:"https://b.ru"},
    {title:"c.ru",url:"https://other.ru"}, {title:"label",url:"bad"},
    {title:"news",url:"https://news.ru"}
  ];
  const answer = "a.ru b.ru https://a.rub.ru a.rub.ru/foo a.rub.ruX a.ruc.ru a.runews (x, y) Пример";
  assert.equal(selectYandexOverview({status:"ok",results,answer},5).answer,answer);
  const error = {status:"blocked",answer:"a.rub.ru",results:[]};
  assert.equal(selectYandexOverview(error,1),error);
});

test("Only a complete Yandex rating footer is removed and notices survive", () => {
  const results = [{title:"a.ru",url:"https://a.ru"}, {title:"b.ru",url:"https://www.b.ru"}];
  const notices = "*РКН: уведомление ИИ может ошибаться — проверяйте важное.";
  const body = "Ответ. a.rub.ru Оценить ответ 2 источника a.ru b.ru " + notices + " Подробнее";
  const clean = selectYandexOverview({status:"ok",results,answer:body,mode:"ai_overview"},2);
  assert.equal(clean.answer, "Ответ. (a.ru, b.ru)\n\n" + notices);
  const report = searchReport("search","yandex-search",{},clean);
  assert.doesNotMatch(report,/\n   b\.ru/u);
  assert.match(report,/https:\/\/www\.b\.ru/u);
  for (const answer of [body.replace("2 источника","3 источника"),body.replace("a.ru b.ru","a.ru x.ru")]) {
    assert.ok(selectYandexOverview({status:"ok",results,answer},1).answer.includes("Оценить ответ"));
  }
});

test("A site-only result never turns a page title into a link to the root", () => {
  const result={mode:"web", status:"ok", source:"saved_html", results:[
    {title:"The Python Tutorial",source_url:"https://docs.python.org/"},
    {title:"Python reference",url:"https://docs.python.org/3/reference/",source_url:"https://docs.python.org/"},
  ]};
  for(const id of ["google-search","yandex-search"]){
    const report=searchReport("read_saved_page",id,{},result);
    assert.ok(report.includes("1. The Python Tutorial\n   Только сайт — [docs.python.org](https://docs.python.org/)"));
    assert.ok(!report.includes("[The Python Tutorial]"));
    assert.ok(report.includes("[Python reference](https://docs.python.org/3/reference/)"));
    assert.equal(report.split("Только сайт").length,2);
  }
});

test("Default report keeps the user explanation separate from service metadata", () => {
  const value = {mode:"web", status:"ok", query:"Python", source:"browser_extension", visibility:"hidden",
    results:[{title:"Первый",url:"https://example.org/a",snippet:"Описание"},{title:"Второй",url:"https://example.org/b",snippet:"Описание"}],
    google_account:0,account_verified:true,tab_check:{created:0,new_tabs:0}};
  const report = searchReport("search","google-search",{comment:"Проверяю справку.",report_title:"Уроки"},value);
  assert.match(report,/^Уроки.*Google/u);
  assert.equal(report.split("Описание").length,2);
  assert.match(report,/Проверяю справку\./u);
  assert.match(report,/Новых вкладок не было/u);
  assert.match(report,/аккаунт №0/u);
  assert.doesNotMatch(report,/browser_extension|structuredContent|account_verified|status|tab_check/u);
  const blocked = searchReport("search","yandex-search",{}, {status:"blocked",message:"Откройте search_url.",search_url:"https://ya.ru/"});
  assert.doesNotMatch(blocked,/search_url|blocked/u);
  assert.match(blocked,/Открыть поиск/u);
});

test("A conversational card avoids repeating the title, query and provider", () => {
  const value = {mode:"ai_mode",visibility:"auto",status:"ok",answer:"19",results:[],
    ai_mode_bridge:"imagegen",query:"Не дублировать вопрос",conversation_id:"session"};
  const report = searchReport("search","google-search",{report_title:"Проверка AI Mode"},value);
  assert.equal(report.split("\n")[0],"Проверка AI Mode · Google · через ImageGen");
  assert.doesNotMatch(report,/Нет ссылок|Не дублировать вопрос/iu);
  assert.match(report,/Код беседы для продолжения/u);
});

test("A Patents traffic restriction ends parsing even with an empty result list", () => {
  const page = "<html><head><title>Sorry...</title></head><body>Your network may be sending automated queries.</body></html>";
  assert.equal(parsePage("patents",2,page,"https://patents.google.com/?q=test").status, "blocked");
  assert.equal(parsePage("patents",2,page.replace("automated queries","questions"),"https://patents.google.com/?q=test").status, "layout_unrecognized");
});

test("Shopping skips the help link before applying the limit and preserves the price", () => {
  const page = '<div data-product-id="123"><h3>Headphones</h3>' +
    '<a href="https://support.google.com/googleshopping/answer/9128904">Help</a>' +
    '<a href="/aclk?ad=1">Ad</a><a href="https://example.org/item/123">Merchant</a>' +
    '<span itemprop="price">39 USD</span></div>';
  const out = parsePage("shopping",1,page,"https://www.google.com/search?q=headphones&udm=28");
  assert.equal(out.results[0].url,"https://example.org/item/123");
  assert.equal(out.results[0].price,"39 USD");
  assert.equal(out.results[0].title,"Headphones");
  assert.equal(parsePage("shopping",1,page.replace("https://example.org/item/123","/search?q=other"),
    "https://www.google.com/search?q=headphones&udm=28").results.length,0);
});

test("Google Shopping viewer cards keep the current price and label their source, even without a seller link", () => {
  const url = "https://www.google.com/search?q=sneakers&udm=28";
  const tile = '<div data-pid="6867759586498070865" data-cid="3077215883371331374"><product-viewer-entrypoint>' +
    '<div class="gkQHve">Кеды Nike Air Force 1</div><div role="group">' +
    '<span class="DzWaXc">5&nbsp;999,00&nbsp;₽</span><span class="DoCHT">9 999 ₽</span></div>' +
    '<span class="WJMUdc">Sneaker Street</span><div role="button"></div>' +
    '<a href="https://support.google.com/googleshopping/answer/9128904">Справка</a></product-viewer-entrypoint></div>';
  const parse = html => excludeShoppingHelp(parsePage("shopping", 2, html, url + "&authuser=1&ved=abc"));
  const result = parse(tile + tile + tile.replace("Nike Air Force 1", "New Balance 574"));
  assert.equal(result.status, "ok");
  assert.equal(result.results.length, 2);
  assert.deepEqual(result.results[0], { title:"Кеды Nike Air Force 1", price:"5 999,00 ₽", merchant:"Sneaker Street", source_url:url });
  const report = searchReport("search", "google-search", {}, { ...result, mode:"shopping" });
  assert.match(report, /Sneaker Street · 5 999,00 ₽/u);
  assert.match(report, /Выдача Google Покупок/u);
  assert.doesNotMatch(report, /9 999|support\.google|authuser|ved=/u);
  for (const invalid of [tile.replace("DzWaXc", "DoCHT"), tile.replace("5&nbsp;999,00&nbsp;₽", "Нет цены"),
    tile.replace("WJMUdc", "unknown"), tile.replace("gkQHve", "unknown")]) {
    assert.equal(parse(invalid).results.length, 0);
  }
  const fake = { ...result.results[0], source_url: "https://support.google.com/search?q=test&udm=28" };
  assert.equal(excludeShoppingHelp({status:"ok",results:[fake]}).results.length,0);
});

test("Yandex refresh accepts an explicit, bounded slot only for Yandex", () => {
  const request = {mode:"refresh_accounts",provider:"yandex-search",limit:1,visibility:"visible"};
  assert.equal(bridgeJob({...request,yandex_account:0}),true);
  for (const n of [-1,10,1.5,"1",null]) assert.equal(bridgeJob({...request,yandex_account:n}),false);
  assert.equal(bridgeJob({...request,yandex_account:0,provider:"google-search"}),false);
  assert.equal(bridgeJob({...request,google_account:1}),false);
  assert.equal(bridgeJob({...request,yandex_account:1,visibility:"hidden"}),false);
});

test("Yandex keeps known slots when reordered and rejects an unconfirmed switch", () => {
  const old = [{login:"first",index:3},{login:"second",index:0}];
  const accounts = [{login:"third"},{login:"second"},{login:"first"},{login:"first"}];
  const result = resolveProfiles(old,{accounts,current:"first"},"second");
  assert.deepEqual(result.yandexAccounts.map(x=>x.index),[1,0,3]);
  assert.equal(result.yandexRefreshStatus,"switch_required");
  assert.equal(result.yandexAccount,3);
  assert.equal(resolveProfiles(old,{accounts,current:"second"},"second").yandexRefreshStatus,"ok");
  assert.equal(resolveProfiles(old,{accounts:[]}).yandexRefreshStatus,"empty");
  assert.equal(resolveProfiles(old,{reason:"blocked"}).yandexAccount,null);
  assert.equal(resolveProfiles(old,{accounts}).yandexAccount,null);
});

test("Google waits for registration and checks readiness before the single scan", async t => {
  const prior={tabs:chrome.tabs,scripting:chrome.scripting,local:chrome.storage.local};
  t.after(()=>{chrome.tabs=prior.tabs;chrome.scripting=prior.scripting;chrome.storage.local=prior.local;});
  const storage={googleAccounts:[{index:2,email:"old@example.test"}],googleAccount:2};
  chrome.storage.local={get:async()=>storage,set:async values=>Object.assign(storage,values)};
  const removed=[];
  let probes=0, reads=0, scans=0;
  chrome.tabs={query:async()=>[],create:async()=>({id:53}),remove:async id=>removed.push(id),
    get:async()=>{if(++reads===1)throw Error("not registered");return {url:"https://www.google.com/",status:"complete"}}};
  chrome.scripting={executeScript:async ({args})=>{
    if(!args)return [{result:++probes===2}];
    scans++;
    return [{result:[{index:0,email:"new@example.test"},{index:1,email:"old@example.test"}]}];
  }};
  const value=await search({provider:"google-search",mode:"refresh_accounts",visibility:"visible",limit:1});
  assert.equal(value.refresh_status,"ok");
  assert.equal(value.current_account,1);
  assert.deepEqual(removed,[53]);
  assert.deepEqual([reads,probes,scans],[3,2,1]);
});

test("Google recovers a network error once, only on its own untouched home tab before scanning", async t => {
  const prior={tabs:chrome.tabs,scripting:chrome.scripting,local:chrome.storage.local};
  t.after(()=>{chrome.tabs=prior.tabs;chrome.scripting=prior.scripting;chrome.storage.local=prior.local;});
  const home="https://www.google.com/";
  for (const [existing,url,errors,successful,retries] of [
    [false,home,1,true,1], [false,home,2,false,1],
    [true,home,1,false,0], [false,home+"search?q=other",1,false,0]
  ]) {
    const storage={googleAccounts:[{index:2,email:"old@example.test"}],googleAccount:2};
    chrome.storage.local={get:async()=>storage,set:async values=>Object.assign(storage,values)};
    const removed=[],updates=[];
    let checks=0,scans=0;
    chrome.tabs={query:async()=>existing?[{id:91}]:[],create:async()=>({id:53}),
      get:async()=>({url,status:"complete"}),update:async(id,options)=>updates.push([id,options.url]),
      remove:async id=>removed.push(id)};
    chrome.scripting={executeScript:async ({args})=>{
      if(!args){
        if(++checks<=errors)throw Error("Frame with ID 0 is showing error page");
        return [{result:true}];
      }
      scans++;
      return [{result:[{index:0,email:"old@example.test"}]}];
    }};
    const result=await search({provider:"google-search",mode:"refresh_accounts",visibility:"visible",limit:1});
    assert.equal(result.refresh_status,successful?"ok":"failed");
    assert.equal(result.current_account,successful?0:2);
    assert.equal(scans,successful?1:0);
    assert.deepEqual(updates,retries?[[53,home]]:[]);
    assert.deepEqual(removed,existing?[]:[53]);
  }
});

test("Yandex waits for a new tab to register and never closes a user's existing tab", async t => {
  const prior = {tabs:chrome.tabs,scripting:chrome.scripting,local:chrome.storage.local};
  t.after(()=>{chrome.tabs=prior.tabs; chrome.scripting=prior.scripting; chrome.storage.local=prior.local;});
  const storage = {};
  const removed = [], reads = [];
  chrome.storage.local = {get:async()=>storage,set:async values=>Object.assign(storage,values)};
  let count=0;
  chrome.tabs = {create:async()=>({id:82}),get:async()=>{
    if (++count===1) throw Error("not registered yet");
    return {url:"https://ya.ru/",status:"complete"};
  },remove:async id=>removed.push(id),query:async()=>[{id:71,status:"complete"}]};
  chrome.scripting = {executeScript:async ({target,args})=>{
    reads.push([target.tabId,args[1]]);
    return [{result:{accounts:[{login:"first"}],current:"first"}}];
  }};
  await refreshYandexAccounts();
  assert.equal(storage.yandexRefreshStatus,"ok");
  assert.equal(count,2);
  assert.equal(storage.yandexAccount,0);
  chrome.tabs.create=async()=>{throw Error("tab not allowed")};
  await refreshYandexAccounts();
  assert.deepEqual(reads,[[82,undefined],[71,true]]);
  assert.deepEqual(removed,[82]);
  assert.equal(storage.yandexRefreshStatus,"ok");
  assert.equal(await refreshYandexAccounts(9),false);
  assert.equal(storage.yandexAccount,0);
  chrome.tabs.query=async()=>[];
  await refreshYandexAccounts();
  assert.equal(storage.yandexRefreshStatus,"profile_page");
  assert.equal(storage.yandexAccount,null);
});

test("Visible Patents reads only the original tab and rejects redirected content", async t => {
  const before=chrome.scripting;
  t.after(()=>{chrome.scripting=before;});
  const url = new URL("https://patents.google.com/?q=charging&country=US");
  let redirect=false;
  chrome.scripting = {executeScript:async ({target,args})=>{
    assert.equal(target.tabId,81);
    assert.equal(args[1],true);
    const body = JSON.stringify({results:{total_num_results:1,num_page:0,cluster:[{result:[
      {id:"patent/US123B1/en",patent:{title:"Charging",publication_number:"US123B1"}}]}]}});
    return [{result:{address:redirect?"https://example.org":args[0],html:body}}];
  }};
  assert.equal((await readPatentTab(81,url,1)).results[0].publication_number,"US123B1");
  redirect=true;
  assert.equal((await readPatentTab(81,url,1)).results.length,0);
});
