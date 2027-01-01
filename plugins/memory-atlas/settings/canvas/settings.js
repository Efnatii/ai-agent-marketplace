// Профиль Node-RED. В каталоге userDir хранится скомпилированный поток, а не публикации.
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {DatabaseSync} = require('node:sqlite');
const {execFile} = require('node:child_process');
const os = require('node:os');
const {join, resolve} = path;
const raw = f => fs.readFileSync(join(__dirname, f), 'utf8').replace(/^\uFEFF/, '');
const home = resolve(process.env.ATLAS_PROFILE || join(os.homedir(), '.memory-atlas'));
const client = join(home, 'client');
const userDir = join(client, 'desk');
const requests = join(home, 'Запросы');
const inbox = resolve(process.env.ATLAS_QUEUE || join(home, 'Очередь'));
const catalog = join(client, 'catalog');
const staging = join(requests, '.uploads');
const bin = resolve(process.env.ATLAS_BIN || join(home, 'bin'));
const models = resolve(process.env.ATLAS_MODELS || join(home, 'models'));
const port = Number(process.env.ATLAS_PORT || 18764);
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw Error('ATLAS_PORT');
const origin = 'http://127.0.0.1:' + port;
const settingsFile = join(client, 'desk.json');
const prefs = Object.assign(JSON.parse(raw('defaults.json')), fs.existsSync(settingsFile) ?
  JSON.parse(fs.readFileSync(settingsFile, 'utf8').replace(/^\uFEFF/, '')) : {});
for (const dir of [userDir, requests, staging]) {
  fs.mkdirSync(dir, {recursive:true, mode:0o700});
  if (fs.lstatSync(dir).isSymbolicLink()) throw Error('Недопустимый путь профиля');
}
const token = join(userDir, '.credential-secret');
if (!fs.existsSync(token)) fs.writeFileSync(token, crypto.randomBytes(32).toString('hex'), {flag:'wx',mode:0o600});

// Сборка экспортируемой конфигурации из отдельных редактируемых узлов Node-RED.
const flow = JSON.parse(raw('nodes.json'));
for (const n of flow) {
  if (n.type !== 'function') continue;
  n.func = (n.parts || []).map(x => raw('nodes/' + x + '.fn')).join('\n');
  delete n.parts;
  Object.assign(n, {initialize:'',finalize:'',libs:[],timeout:0,noerr:0});
}
fs.writeFileSync(join(userDir, 'atlas.json'), JSON.stringify(flow, null, 2));
const runtime = Object.freeze({
  root:__dirname, fs, path, crypto, DatabaseSync, execFile, os, URL, home, client, requests, inbox, catalog, staging,
  bin, models, port, origin, prefs, raw, userDir,
  webRoutes:JSON.parse(raw('providers.json')),webAccounts:new Map(),webSetup:{},
  journal:{started:new Date().toISOString(),session:crypto.randomUUID(),revision:0,lost:0,query:new Map(),snapshots:new Map(),pending:null},
  uvx:join(os.homedir(), '.local', 'bin', 'uvx.exe'),
  loadHash:() => import('imghash'),
  TextDecoder, fetch, AbortSignal, html:require('htmlparser2'),
  acorn:require('acorn'),stripTypes:require('node:module').stripTypeScriptTypes,
  markdown:require('markdown-it')({html:false,linkify:false}),
  node:process.execPath, env:process.env,
  jobs:new Map(), active:new Set(), reading:new Set(), pending:[], now:()=>performance.now(),
  index:{loaded:false,rows:new Map(),graphs:new Map(),bytes:0},AbortController,
  runner:require('./adapters.cjs')({userDir,models,prefs})
});
const hosts = new Set(['127.0.0.1:'+port, 'localhost:'+port]);
const policy = [
  "default-src 'none'", "script-src 'self'", "worker-src 'self'", "style-src 'self' 'unsafe-inline'",
  "img-src 'self' blob: data:", "connect-src 'self'", "font-src 'self'",
  "base-uri 'none'", "form-action 'none'", "frame-ancestors 'none'", "object-src 'none'"
].join('; ');
module.exports = {
  userDir, flowFile:'atlas.json', uiPort:port, uiHost:'127.0.0.1',
  httpAdminRoot:false, disableEditor:true, httpNodeRoot:'/', httpStatic:false, apiMaxLength:'5mb',
  externalModules:{autoInstall:false,palette:{allowInstall:false,allowUpdate:false,allowUpload:false},modules:{allowInstall:false}},
  nodesIncludes:['10-function.js','21-httpin.js','20-inject.js','25-catch.js'],
  functionExternalModules:false, exportGlobalContextKeys:false, functionGlobalContext:{atlas:runtime},
  credentialSecret:fs.readFileSync(token,'utf8').trim(), diagnostics:{enabled:false},runtimeState:{enabled:false},
  logging:{console:{level:'warn',metrics:false,audit:false}},
  httpNodeMiddleware(req,res,next) {
    res.set({'Content-Security-Policy':policy,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
      'X-Frame-Options':'DENY','Cross-Origin-Resource-Policy':'same-origin','Referrer-Policy':'no-referrer',
      'Permissions-Policy':'camera=(), microphone=(), geolocation=()'});
    const host = req.headers.host;
    if (!hosts.has(host) || (req.headers.origin && req.headers.origin !== 'http://'+host)) return res.sendStatus(403);
    const noBody=req.headers['x-atlas-output']==='agent'&&(/^\/api\/(info|board|library|targets|history|projects|webmap|versions)$/.test(req.path))&&
      !req.headers['transfer-encoding']&&Number(req.headers['content-length']||0)===0;
    if (req.method === 'POST' && (req.headers['x-atlas-client'] !== '1' || (!noBody&&!req.is('application/json')) ||
        (req.headers['sec-fetch-site'] && req.headers['sec-fetch-site'] !== 'same-origin'))) return res.sendStatus(403);
    next();
  }
};
