import { access, readFile, rename, writeFile } from "node:fs/promises";
import { get } from "node:http";
import { basename, join } from "node:path";
import { stdin, stdout } from "node:process";
import { createInterface } from "node:readline";
import { setTimeout as delay } from "node:timers/promises";

const [output, testPage, ownerPid, port, adapterDirectory] = process.argv.slice(2);
const url = new URL(testPage);
const origin = new URL("http://127.0.0.1:" + port);
const framePath = join(output, "viewport.png");
const requestPath = join(output, "viewport.tmp");

function readTargets() {
    return new Promise((resolve, reject) => {
        const request = get(new URL("/json/list", origin), { signal: AbortSignal.timeout(3500) }, response => {
            if (response.statusCode !== 200) {
                response.resume();
                reject(new Error("The new browser did not provide its CDP target list"));
                return;
            }
            response.setEncoding("utf8");
            let body = "";
            response.on("data", chunk => {
                body += chunk;
                if (body.length > 65536) request.destroy(new Error("CDP returned an oversized target list"));
            });
            response.on("end", () => {
                try { resolve(JSON.parse(body)); } catch (error) { reject(error); }
            });
            response.on("error", reject);
        });
        request.on("error", reject);
    });
}

async function findTarget() {
    const until = performance.now() + 7000;
    while (performance.now() < until) {
        const targets = (await readTargets()).filter(target => target.type === "page" && target.url === url.href);
        if (targets.length > 1) throw new Error("The new browser has ambiguous test page targets");
        if (targets.length === 1) {
            const address = new URL(targets[0].webSocketDebuggerUrl);
            if (address.protocol !== "ws:" || address.hostname !== origin.hostname ||
                address.port !== origin.port || address.username || address.password ||
                !/^\/devtools\/page\/[A-Za-z0-9-]+$/.test(address.pathname) || address.search || address.hash) {
                throw new Error("The page WebSocket does not belong to the verified loopback CDP listener");
            }
            return address;
        }
        await delay(100);
    }
    throw new Error("The new browser did not load the requested test page");
}

async function openSocket(address) {
    const socket = new WebSocket(address);
    try {
        await new Promise((resolve, reject) => {
            socket.addEventListener("open", resolve, { once: true });
            socket.addEventListener("error", () => reject(new Error("The page WebSocket did not connect")), { once: true });
            AbortSignal.timeout(4000).addEventListener("abort",
                () => reject(new Error("The page WebSocket timed out")), { once: true });
        });
        return socket;
    } catch (error) {
        socket.close();
        throw error;
    }
}

function report(value) {
    stdout.write(JSON.stringify(value) + "\n");
}

function inTestPage(address) {
    const current = new URL(address);
    if (url.protocol === "file:") {
        return current.protocol === "file:" && current.host === url.host && current.pathname === url.pathname;
    }
    return current.origin === url.origin;
}

async function exists(path) {
    try {
        await access(path);
        return true;
    } catch (error) {
        if (error.code !== "ENOENT") throw error;
        return false;
    }
}

async function checkPermission(request) {
    if (!adapterDirectory || request.manual === true) return;
    const epoch = request.reviewEpoch;
    const runRoot = join(adapterDirectory, "..", "..");
    const run = JSON.parse(await readFile(join(runRoot, "run.json"), "utf8"));
    if (typeof epoch !== "string" || !/^[a-f0-9]{32}$/.test(epoch) || run.state !== "ready" ||
        run.review_epoch !== epoch || run.process?.adapter !== basename(adapterDirectory) ||
        await exists(join(adapterDirectory, "review-" + epoch + ".hold")) ||
        await exists(join(runRoot, "desktop-" + epoch + ".hold"))) {
        throw new Error("The agent's review permission was revoked");
    }
}

async function run(socket) {
    const pending = new Map();
    const input = createInterface({ input: stdin, crlfDelay: Infinity });
    let sequence = 0;
    let frames = Promise.resolve();
    let latest;
    let streamError;
    let firstFrameReady;
    let disconnected = false;
    const frameReady = new Promise(resolve => { firstFrameReady = resolve; });

    function call(method, params = {}) {
        return new Promise((resolve, reject) => {
            if (socket.readyState !== WebSocket.OPEN) {
                reject(new Error("The private browser disconnected"));
                return;
            }
            const id = ++sequence;
            const timeout = setTimeout(() => {
                pending.delete(id);
                reject(new Error("The private browser timed out in " + method));
            }, 4000);
            pending.set(id, response => {
                clearTimeout(timeout);
                pending.delete(id);
                if (response.error) reject(new Error(method + ": " + response.error.message));
                else resolve(response.result);
            });
            try {
                socket.send(JSON.stringify({ id, method, params }));
            } catch (error) {
                pending.delete(id);
                clearTimeout(timeout);
                reject(error);
            }
        });
    }

    async function publish({ data, sessionId }) {
        if (data !== latest) {
            await writeFile(requestPath, Buffer.from(data, "base64"));
            for (let attempt = 0; ; attempt += 1) {
                try {
                    await rename(requestPath, framePath);
                    break;
                } catch (error) {
                    if (attempt === 5 || !["EPERM", "EACCES", "EBUSY"].includes(error.code)) throw error;
                    await delay(30);
                }
            }
            latest = data;
        }
        await call("Page.screencastFrameAck", { sessionId });
        firstFrameReady();
    }

    socket.addEventListener("message", event => {
        const message = JSON.parse(event.data);
        pending.get(message.id)?.(message);
        if (message.method === "Page.screencastFrame") {
            frames = frames.then(() => publish(message.params)).catch(error => {
                streamError = error;
                input.close();
            });
        }
    });
    socket.addEventListener("close", () => {
        disconnected = true;
        input.close();
    }, { once: true });

    async function viewport() {
        const { frameTree } = await call("Page.getFrameTree");
        const address = frameTree.frame.url;
        if (!address || address === "about:blank") throw new Error("The document is still loading");
        if (!inTestPage(address)) throw new Error("The tab did not load the requested test page");
        const { result } = await call("Runtime.evaluate", {
            expression: "({ width: innerWidth, height: innerHeight, address: location.href, ready: document.readyState !== 'loading' })",
            returnByValue: true,
        });
        const value = result.value;
        if (!value || !value.ready || value.width < 1 || value.height < 1 || value.address === "about:blank") {
            throw new Error("The document is still loading");
        }
        if (!inTestPage(value.address)) throw new Error("The tab did not load the requested test page");
        return value;
    }

    async function waitForViewport() {
        const until = performance.now() + 4000;
        while (true) {
            try {
                return await viewport();
            } catch (error) {
                if (performance.now() >= until || !/active page|loading|context/i.test(error.message)) throw error;
            }
            await delay(100);
        }
    }

    async function click(request) {
        const { x, y } = request;
        if (![x, y].every(n => Number.isFinite(n) && n >= 0 && n < 1)) {
            throw new Error("Coordinates must lie within the viewport from 0 inclusive to 1 exclusive");
        }
        const { width, height } = await viewport();
        const point = { x: width * x, y: height * y, button: "left", clickCount: 1 };
        await checkPermission(request);
        await call("Input.dispatchMouseEvent", { type: "mousePressed", ...point, buttons: 1 });
        await call("Input.dispatchMouseEvent", { type: "mouseReleased", ...point, buttons: 0 });
        return { x: point.x, y: point.y };
    }

    try {
        const { width, height } = await waitForViewport();
        await call("Page.startScreencast", { format: "png", maxWidth: 980, maxHeight: 720 });
        await Promise.race([
            frameReady,
            delay(5500, undefined, { ref: false }).then(() => { throw new Error("No viewport frame arrived"); }),
        ]);
        if (streamError) throw streamError;
        report({ ready: true, pid: Number(ownerPid), width, height, frame: framePath });

        for await (const line of input) {
            let request;
            try {
                if (line.length > 2048) throw new Error("Viewport request is too large");
                request = JSON.parse(line);
                if (!Number.isSafeInteger(request.id) || request.action !== "click") {
                    throw new Error("A viewport click with an integer request ID is required");
                }
                report({ id: request.id, ok: true, result: await click(request) });
            } catch (error) {
                report({ id: request?.id ?? null, ok: false, error: error.message });
            }
        }
        if (streamError) throw streamError;
        if (disconnected) throw new Error("The private browser disconnected");
        await frames;
        await call("Page.stopScreencast");
    } finally {
        input.close();
        socket.close();
    }
}

await run(await openSocket(await findTarget()));
