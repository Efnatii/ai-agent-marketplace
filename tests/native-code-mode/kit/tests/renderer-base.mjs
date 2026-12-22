import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { readFile, readdir, stat, writeFile } from "node:fs/promises";
import { join, win32 } from "node:path";
import { createInterface } from "node:readline";
import { setTimeout as delay } from "node:timers/promises";
import { pathToFileURL } from "node:url";
import { promisify } from "node:util";

const [run, attempt, check = "history"] = process.argv.slice(2);
assert.match(attempt, /^[1-9]\d{0,2}$/);
assert(["history", "scroll", "media", "error-host", "history-panel", "history-load", "parallel-tabs",
    "paired-output", "paired-scroll", "syntax-display", "service-cells", "powershell-display", "stop-display", "stop-panel", "live-wait", "saved-live-wait"].includes(check));
const readJson = async name => JSON.parse((await readFile(join(run, name), "utf8")).replace(/^\uFEFF/, ""));
const proof = await readJson(`desktop-launch-${attempt}.json`);
const profile = await readJson("desktop-profile.json");
assert.equal(proof.phase, "placed");
assert.equal(proof.candidate, profile.candidate);
assert.equal(proof.window.Pid, proof.pid);
assert.equal(proof.window.WindowDesktop, proof.desktop);
assert.equal(proof.window.ActiveDesktop, proof.beforeDesktop);
assert.notEqual(proof.desktop, proof.beforeDesktop);
assert(proof.window.SameForegroundWindow);
assert(Number.isInteger(proof.debugPort));

const origin = new URL(`http://127.0.0.1:${proof.debugPort}`);
const findPage = async () => {
    const pages = await fetch(new URL("/json/list", origin), { signal: AbortSignal.timeout(3000) }).then(response => response.json());
    return pages.find(page => page.type === "page" && /^(app|file):/.test(page.url));
};
let page;
for (let retry = 0; retry < 20 && !page; retry++) {
    page = await findPage();
    if (!page) await delay(400);
}
assert(page, "No Codex renderer found on the verified process endpoint");
const endpoint = new URL(page.webSocketDebuggerUrl);
assert.equal(endpoint.host, origin.host);
const socket = new WebSocket(endpoint);
await new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error("Renderer connection timed out")), 5000);
    socket.addEventListener("open", () => { clearTimeout(timer); resolve(); }, { once: true });
    socket.addEventListener("error", event => { clearTimeout(timer); reject(event); }, { once: true });
});
let next = 0;
const pending = new Map();
const inspectedSessions = new Set();
const rendererErrors = [];
let mountedWidgetObserver;
socket.addEventListener("message", event => {
    const response = JSON.parse(event.data);
    pending.get(response.id)?.(response);
    if (!inspectedSessions.has(response.sessionId) || rendererErrors.length >= 24) return;
    if (response.method === "Runtime.exceptionThrown") {
        const detail = response.params.exceptionDetails;
        rendererErrors.push({ source: "exception", text: (detail.exception?.description ?? detail.text).slice(0, 340) });
    } else if (response.method === "Log.entryAdded" && response.params.entry.level === "error") {
        const entry = response.params.entry;
        rendererErrors.push({ source: entry.source, text: entry.text.slice(0, 340) });
    }
});
function call(method, params = {}, sessionId) {
    const id = ++next;
    return new Promise((resolve, reject) => {
        const timer = setTimeout(() => {
            pending.delete(id);
            reject(new Error(`Timed out: ${method}`));
        }, 7000);
        pending.set(id, response => {
            clearTimeout(timer);
            pending.delete(id);
            if (response.error) reject(new Error(response.error.message));
            else resolve(response.result);
        });
        socket.send(JSON.stringify({ id, method, params, sessionId }));
    });
}
async function observeMountedWidgets() {
    const observed = await call("Runtime.evaluate", {
        expression: `(${function () {
            const selector = "webview,iframe";
            const isWidget = node => node.tagName === "WEBVIEW" ||
                (node.tagName === "IFRAME" && /Native|Code Mode/i.test(node.title));
            const mounted = new Set([...document.querySelectorAll(selector)].filter(isWidget));
            const initial = mounted.size;
            const events = [];
            let peak = initial;
            let eventCount = 0;
            const start = performance.now();
            function update(node, added) {
                if (added ? !isWidget(node) || mounted.has(node) : !mounted.has(node)) return;
                if (added) mounted.add(node);
                else mounted.delete(node);
                peak = Math.max(peak, mounted.size);
                eventCount++;
                if (events.length < 256) events.push({ action: added ? "mounted" : "unmounted",
                    title: node.title, count: mounted.size, ms: Math.round(performance.now() - start) });
            }
            function updateTree(node, added) {
                if (node.nodeType !== Node.ELEMENT_NODE) return;
                if (node.matches(selector)) update(node, added);
                for (const widget of node.querySelectorAll(selector)) update(widget, added);
            }
            function collect(records) {
                for (const record of records) {
                    if (record.type === "attributes") {
                        if (record.target.matches(selector)) update(record.target, isWidget(record.target));
                        continue;
                    }
                    for (const node of record.removedNodes) updateTree(node, false);
                    for (const node of record.addedNodes) updateTree(node, true);
                }
            }
            const observer = new MutationObserver(collect);
            observer.observe(document.documentElement, { subtree: true, childList: true, attributes: true,
                attributeFilter: ["title"] });
            return { finish() {
                collect(observer.takeRecords());
                observer.disconnect();
                return { initial, peak, final: mounted.size, eventCount, events,
                    startedEpochMs: performance.timeOrigin + start };
            } };
        }})()`,
    });
    assert(!observed.exceptionDetails && observed.result.objectId, "No renderer widget observer");
    return observed.result.objectId;
}
async function evaluate(fn, value, { contextId, sessionId } = {}) {
    const answer = await call("Runtime.evaluate", {
        expression: `(${fn})(${JSON.stringify(value)})`,
        returnByValue: true,
        awaitPromise: true,
        contextId,
    }, sessionId);
    if (answer.exceptionDetails) throw new Error(answer.exceptionDetails.exception?.description);
    return answer.result.value;
}
export { assert, call, evaluate, readJson, observeMountedWidgets, run, attempt, profile, proof, rendererErrors, inspectedSessions, socket, delay, join, writeFile };
