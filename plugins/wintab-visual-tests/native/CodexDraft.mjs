import { setTimeout as delay } from "node:timers/promises";
import { existsSync } from "node:fs";

const [port, prompt] = process.argv.slice(2);
const mode = process.argv[4];
if (!["init","write","verify","clear","empty"].includes(mode) || !/^WT-[0-9a-f]{16}$/.test(prompt)) throw Error("Invalid disposable test");
const origin = new URL("http://127.0.0.1:" + port);
const response = await fetch(new URL("/json/list", origin), { signal: AbortSignal.timeout(3500), redirect: "error" });
if (!response.ok) throw new Error("Cannot list test renderer targets");
const pages = (await response.json()).filter(page => page.type === "page" && page.url.startsWith("app://"));
if (pages.length !== 1) throw new Error("Expected one Codex app renderer in the test process");
const address = new URL(pages[0].webSocketDebuggerUrl);
if (address.protocol !== "ws:" || address.hostname !== origin.hostname || address.port !== origin.port ||
    address.username || address.password || !address.pathname.startsWith("/devtools/page/")) {
    throw new Error("Invalid WebSocket endpoint for the verified test renderer");
}
const worker = new WebSocket(address);
await new Promise((resolve, reject) => {
    worker.addEventListener("open", resolve, { once: true });
    worker.addEventListener("error", () => reject(new Error("Cannot connect to the test renderer")), { once: true });
    delay(4000, undefined, { ref: false }).then(() => reject(new Error("Test renderer connection timed out")));
});
const pending = new Map();
let number = 0;
worker.addEventListener("message", event => {
    const message = JSON.parse(event.data);
    pending.get(message.id)?.(message);
});

function call(method, params = {}) {
    return new Promise((resolve, reject) => {
        const id = ++number;
        const timer = setTimeout(() => {
            pending.delete(id);
            reject(new Error(method + " timed out"));
        }, 5000);
        pending.set(id, response => {
            clearTimeout(timer);
            pending.delete(id);
            if (response.error) reject(new Error(response.error.message));
            else resolve(response.result);
        });
        worker.send(JSON.stringify({ id, method, params }));
    });
}

async function evaluate(func, argument) {
    if (!process.env.WINTAB_REVIEW_STOP || !process.env.WINTAB_VISIT_STOP ||
        existsSync(process.env.WINTAB_REVIEW_STOP) || existsSync(process.env.WINTAB_VISIT_STOP)) {
        throw new Error("Desktop changed during test, leaving the test window for review");
    }
    const reply = await call("Runtime.evaluate", {
        expression: "(" + func.toString() + ")(" + JSON.stringify(argument) + ")",
        returnByValue: true,
    });
    if (reply.exceptionDetails) throw new Error("The test renderer rejected the UI inspection");
    return reply.result.value;
}

async function waitFor(getValue, limit, label) {
    const until = performance.now() + limit;
    while (performance.now() < until) {
        const value = await getValue();
        if (value) return value;
        await delay(240);
    }
    throw new Error(label);
}

async function status() {
    return await evaluate(() => {
        if (document.hasFocus()) return null;
        const visible = el => el.getClientRects().length > 0;
        const busy = [...document.querySelectorAll('button')].filter(visible).some(el =>
            /^(?:остановить|прервать|stop|interrupt)(?:\s|$)/iu.test(
                (el.getAttribute("aria-label") || el.title || el.innerText || "").trim()));
        const fields = [...document.querySelectorAll('[contenteditable="true"],textarea')].filter(visible);
        if (busy || fields.length !== 1) return null;
        const el = fields[0];
        return {text: (el.value ?? el.innerText).trim(), busy, focus: document.hasFocus(),
            editors: fields.length, route: location.pathname, type:el.tagName};
    });
}

try {
    if (mode === "init") await waitFor(() => evaluate(() => {
        if (document.hasFocus()) return false;
        const el = [...document.querySelectorAll("button,a")].find(el => el.getClientRects().length &&
            [el.textContent, el.getAttribute("aria-label"), el.getAttribute("title")]
                .some(label => /^(?:Новый чат|New chat)$/iu.test(label?.trim() ?? "")));
        if (!el) return false;
        el.click();
        return true;
    }), 25000, "Missing New chat in isolated app");
    const start = await waitFor(status, 16000, "No unique idle editor");
    const previous = ["verify","clear"].includes(mode) ? prompt : "";
    const expected = ["verify","write"].includes(mode) ? prompt : "";
    if (start.text !== previous) throw Error("Unexpected draft, no action taken");
    if (previous !== expected) {
        const method = await evaluate(({previous,expected}) => {
            if (document.hasFocus()) return null;
            const fields = [...document.querySelectorAll('[contenteditable="true"],textarea')].filter(el=>el.getClientRects().length);
            if (fields.length !== 1) return null;
            const el = fields[0];
            if ((el.value ?? el.innerText).trim() !== previous) return null;
            const view = el.editor?.view ?? el.pmViewDesc?.view;
            if (view?.state?.tr && view.dispatch) {
                if (previous && view.state.doc.textContent !== previous) return null;
                if (expected) view.dispatch(view.state.tr.insertText(expected));
                else view.dispatch(view.state.tr.delete(0,view.state.doc.content.size));
                return "editor transaction";
            }
            if (el instanceof HTMLTextAreaElement) {
                Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,"value").set.call(el,expected);
                el.dispatchEvent(new InputEvent("input",{bubbles:true,inputType:expected?"insertText":"deleteContentBackward",data:expected}));
                return "textarea";
            }
            if (!el.isContentEditable) return null;
            if (expected) {
                const paste = new DataTransfer();
                paste.setData("text/plain",expected);
                el.dispatchEvent(new ClipboardEvent("paste",{bubbles:true,cancelable:true,clipboardData:paste}));
                return "local paste event";
            }
            const walker = document.createTreeWalker(el,NodeFilter.SHOW_TEXT);
            let text;
            while ((text=walker.nextNode())) {
                if (text.nodeValue !== previous) continue;
                const range = document.createRange();
                range.selectNodeContents(text);
                range.deleteContents();
                el.dispatchEvent(new InputEvent("input",{bubbles:true,inputType:"deleteContentBackward"}));
                return "remove exact marker";
            }
            return null;
        },{previous,expected});
        if (!method) throw Error("Draft ownership could not be verified");
        start.method = method;
    }
    await delay(450);
    const end = await waitFor(async () => {
        const value = await status();
        return value && value.text === expected ? value : null;
    },5000,"Draft readback failed");
    process.stdout.write(JSON.stringify({mode, method:start.method, expectedText:end.text===expected, busy:end.busy, focus:end.focus, editors:end.editors})+"\n");
} finally {
    worker.close();
}
