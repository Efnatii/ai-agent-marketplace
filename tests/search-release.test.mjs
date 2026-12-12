import test from "node:test";
import assert from "node:assert/strict";
import { publicResult, checkBodyArgs, mainText, matchesBody, verifyResults, withDocumentDefaults } from "../plugins/google-search/documents.mjs";
import { directSearch } from "../plugins/google-search/direct.mjs";
import { excludeShoppingHelp } from "../plugins/google-search/search-mcp.mjs";
import { searchReport } from "../plugins/google-search/report.mjs";
import { askAssistant } from "../plugins/google-search/extension/assistant.mjs";

test("exact site search reads the specified site by default, respecting explicit opt-out",async()=>{
  const query={mode:"web",limit:1,site:"Docs.Python.org",exact:"control flow",exclude:"javascript"};
  const args=withDocumentDefaults(query);
  assert.equal(args.verify_content,true);
  assert.equal(args.verify_scope,"docs.python.org");
  assert.equal(withDocumentDefaults({...query,verify_content:false}).verify_content,false);
  assert.equal(withDocumentDefaults({...query,site:undefined}).verify_content,undefined);
  assert.equal(withDocumentDefaults({...query,mode:"images"}).verify_content,undefined);
  assert.equal(withDocumentDefaults({...query,site:undefined,host:"example.org"}).verify_content,true);
  const wrong=await verifyResults({status:"ok",results:[{url:"https://other.invalid/doc"}]},args);
  assert.equal(wrong.checked_documents,0);
  assert.equal(wrong.results.length,0);
});

test("public results only, no local URL or credentials",()=>{
  for (const address of ["https://127.0.0.1/","https://[::1]/","http://example.org","https://user@example.org/","https://example.org:8080","https://printer.local/","https://foo/"]) {
    assert.throws(()=>publicResult(address));
  }
  assert.equal(publicResult("https://docs.python.org/3/#a").href,"https://docs.python.org/3/");
});

test("verify the actual document, exclude navigation, no snippet-only match, limit after verification",async()=>{
  const text=mainText('<html><body><nav>javascript</nav><main><p>CONTROL</p><p>Flow and Python</p><script>javascript</script></main></body></html>');
  const args={mode:"web",limit:1,verify_content:true,exact:"control flow",exclude:"javascript",any_of:["python","go"]};
  checkBodyArgs(args);
  assert.ok(matchesBody(text,args));
  assert.ok(!matchesBody("control flows python",args));
  assert.ok(!matchesBody("control flow and python javascript",args));
  assert.ok(!matchesBody("control flow and python",{...args,required_words:["код"]}));
  assert.ok(!matchesBody(mainText('<html><body><main>control flow python<form id="captcha-form"></form></main></body></html>'),args));
  assert.throws(()=>checkBodyArgs({...args,file_type:"pdf"}));
  assert.throws(()=>checkBodyArgs({...args,mode:"chat"}));
  const results=["a","b","c","d"].map(n=>({url:"https://example.org/"+n,snippet:"control flow Python"}));
  const sample=await verifyResults({status:"ok",results},args,async url=>{
    if(url.endsWith("a"))throw Error("timeout");
    return url.endsWith("d")?text:"irrelevant";
  });
  assert.equal(sample.status,"ok");
  assert.deepEqual(sample.results,[results[3]]);
  assert.equal(sample.checked_documents,3);
  const report=searchReport("search","google-search",args,{...sample,mode:"web"});
  assert.match(report,/в тексте найденных страниц/u);
  assert.doesNotMatch(report,/не проверялся/u);
  assert.equal((await verifyResults({status:"ok",results},args,async()=>"irrelevant")).status,"document_filter_unconfirmed");
});

test("RSS fallback keeps the refined query and never retries a provider challenge",async t=>{
  const before=globalThis.fetch;
  t.after(()=>{globalThis.fetch=before});
  const urls=[];
  const news="https://www.google.com/search?tbm=nws&q=NASA+intitle%3AArtemis";
  const run=()=>directSearch("google-search",news,{query:"NASA",mode:"news",limit:1});
  globalThis.fetch=async (u,opts)=>{
    assert.equal(opts.credentials,"omit");
    urls.push(u.href);
    if(u.hostname==="news.google.com")throw new Error("offline");
    return new Response('<html><body><div id="search"><a href="https://example.org/story"><h3>Artemis news from NASA</h3></a></div></body></html>');
  };
  const page=await run();
  assert.equal(page.results[0].url,"https://example.org/story");
  assert.equal(new URL(urls[0]).searchParams.get("q"),"NASA intitle:Artemis");
  assert.deepEqual(urls.slice(1),[news]);
  let tries=0;
  globalThis.fetch=async()=>{tries++;return new Response("blocked",{status:429})};
  assert.equal((await run()).status,"blocked");
  assert.equal(tries,1);
});

test("strict shopping requires an item page and cannot relabel Google, a listing or a checkout",()=>{
  const offer={merchant:"Store",price:"22 ₽",title:"Book"};
  const listing={...offer,source_url:"https://www.google.com/search?q=book&udm=28"};
  const site={...offer,url:"https://store.example.org/book/1"};
  const reject=[listing,...["https://www.google.com/shopping/product/123","https://store.example.org/","https://store.example.org/cart","https://store.example.org/checkout"].map(url=>({...offer,url}))];
  const strict=results=>excludeShoppingHelp({status:"ok",results},{merchant_links_only:true,limit:1});
  assert.equal(strict(reject).status,"merchant_link_unavailable");
  assert.deepEqual(strict([...reject,site]).results,[site]);
});

test("collapsed visible Alice cannot write a draft",async t=>{
  const old=globalThis.document, timer=globalThis.setTimeout;
  t.after(()=>{globalThis.document=old;globalThis.setTimeout=timer});
  globalThis.setTimeout=f=>queueMicrotask(f);
  globalThis.document={location:{hostname:"alice.yandex.ru"},visibilityState:"hidden",
    querySelectorAll:()=>assert.fail("should not access editor")};
  const result=await askAssistant("test");
  assert.equal(result.status,"chat_input_unavailable");
  assert.match(searchReport("search","yandex-search",{}, {...result,mode:"chat",visibility:"visible"}),/панель браузера Codex/u);
});
