import asyncio
import base64
import re
import time
import uuid
from collections import deque
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel

from google_ai_scraper import __version__

THREAD_TTL = 120  # seconds of inactivity before auto-cleanup
PARKED_THREAD_TTL = 1800  # closed-tab threads stay resumable by URL this long
EXTENSION_RECENT_POLL_THRESHOLD = 75.0  # MV3 workers can sleep between alarm wakeups
QUERY_TIMEOUT = 110.0  # seconds — covers MV3 wake latency plus background tab timeout
IMAGE_QUERY_TIMEOUT = 220.0  # seconds — covers MV3 wake latency plus image generation
IMAGE_PICKUP_TIMEOUT = 25.0
IMAGE_OFFER_TTL = 6.0
IMAGE_PREPARE_TIMEOUT = 35.0
PENDING_MAX_WAIT = 20.0  # long-poll cap, below the MV3 30 s idle limit
LOCALE_CODE = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,4})?")
ImageVisibility = Literal["auto", "visible", "hidden"]


class Thread:
    __slots__ = ("thread_id", "created_at", "last_activity", "busy", "parked")

    def __init__(self, thread_id: str):
        self.thread_id = thread_id
        self.created_at = time.monotonic()
        self.last_activity = time.monotonic()
        self.busy = False
        self.parked = False


class PendingQuery:
    __slots__ = ("query_id", "query", "event", "result", "thread_id", "query_type", "mode", "authuser", "hl", "gl")

    def __init__(
        self,
        query: str,
        thread_id: str | None = None,
        mode: str = "pro",
        authuser: int | None = None,
        hl: str | None = None,
        gl: str | None = None,
    ):
        self.query_id: str = uuid.uuid4().hex[:12]
        self.query: str = query
        self.event: asyncio.Event = asyncio.Event()
        self.result: dict | None = None
        self.mode: str = mode
        self.authuser: int | None = authuser
        self.hl: str | None = hl
        self.gl: str | None = gl
        if thread_id:
            self.thread_id = thread_id
            self.query_type = "follow_up"
        else:
            self.thread_id = uuid.uuid4().hex[:12]
            self.query_type = "new"


class PendingImageQuery:
    __slots__ = ("query_id", "prompt", "visibility", "event", "result", "offered_until",
                 "ticket", "accepted", "stage", "progress", "submit_gate", "recovered")

    def __init__(self, prompt: str, visibility: ImageVisibility):
        self.query_id: str = uuid.uuid4().hex[:12]
        self.prompt: str = prompt
        self.visibility = visibility
        self.offered_until = 0.0
        self.ticket: str | None = None
        self.accepted = asyncio.Event()
        self.progress = asyncio.Event()
        self.submit_gate = False
        self.recovered = False
        self.stage = "queued"
        self.event: asyncio.Event = asyncio.Event()
        self.result: dict | None = None


# Shared state — text pipeline
pending_queries: dict[str, PendingQuery] = {}
query_queue: deque[PendingQuery] = deque()
active_threads: dict[str, Thread] = {}
close_queue: deque[str] = deque()  # thread IDs for extension to close
last_poll_time: float = 0.0
work_available = asyncio.Event()  # wakes long-polling /pending

# Shared state — image pipeline
pending_image_queries: dict[str, PendingImageQuery] = {}
image_queue: deque[PendingImageQuery] = deque()
last_visibility_poll: float | None = None
last_imagegen_revision: tuple[float, str] | None = None


def _next_image_query(supports_visibility: bool, supports_ack: bool = False) -> PendingImageQuery | None:
    now = time.monotonic()
    return next((job for job in image_queue
                 if job.offered_until <= now and (not job.ticket or supports_ack)
                 and (supports_visibility or job.visibility == "auto")), None)


async def _cleanup_expired_threads():
    """Periodically expire idle threads."""
    while True:
        await asyncio.sleep(60)
        now = time.monotonic()
        expired = [
            tid
            for tid, t in active_threads.items()
            if not t.busy and (now - t.last_activity) > (PARKED_THREAD_TTL if t.parked else THREAD_TTL)
        ]
        for tid in expired:
            active_threads.pop(tid, None)
            close_queue.append(tid)
        if expired:
            work_available.set()


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_cleanup_expired_threads())
    yield
    task.cancel()
    pending_queries.clear()
    query_queue.clear()
    active_threads.clear()
    close_queue.clear()
    pending_image_queries.clear()
    image_queue.clear()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ResultPayload(BaseModel):
    markdown: str = ""
    citations: list[str] = []
    error: str | None = None


class ImageResultPayload(BaseModel):
    images: list[str] = []  # base64 data URLs of AI-generated images
    error: str | None = None


def _extension_poll_snapshot() -> tuple[str, float | None]:
    if last_poll_time == 0:
        return "never_seen", None

    poll_age = time.monotonic() - last_poll_time
    if poll_age <= EXTENSION_RECENT_POLL_THRESHOLD:
        return "connected", poll_age
    return "stale", poll_age


def _extension_timeout_message() -> str:
    extension_status, poll_age = _extension_poll_snapshot()
    base_message = (
        "Browser extension did not respond in time. "
        "Make sure Edge, Chrome, Firefox, or another supported browser is open, the extension is enabled, "
        "and its server URL matches this server."
    )

    if extension_status == "never_seen":
        return base_message

    return (
        f"{base_message} Last poll was {poll_age:.0f}s ago, "
        "so the Manifest V3 background worker may be idle. "
        "Retry in a few seconds if the browser is already open."
    )


@app.get("/version")
async def version():
    return {"version": __version__}


@app.get("/health")
async def health():
    extension_status, poll_age = _extension_poll_snapshot()
    revision = None
    if last_imagegen_revision and time.monotonic() - last_imagegen_revision[0] <= EXTENSION_RECENT_POLL_THRESHOLD:
        revision = last_imagegen_revision[1]
    return {
        "status": "ok",
        "pending": len(pending_queries),
        "queued": len(query_queue),
        "active_threads": len(active_threads),
        "parked_threads": sum(1 for t in active_threads.values() if t.parked),
        "pending_images": len(pending_image_queries),
        "image_queue": len(image_queue),
        "image_stages": [job.stage for job in pending_image_queries.values()],
        "image_preparation_retries": sum(job.recovered for job in pending_image_queries.values()),
        "extension_connected": extension_status == "connected",
        "extension_status": extension_status,
        "imagegen_extension_revision": revision,
        "last_poll_age_seconds": round(poll_age, 1) if poll_age is not None else None,
        "extension_recent_poll_threshold_seconds": EXTENSION_RECENT_POLL_THRESHOLD,
    }


@app.get("/ask")
async def ask(
    q: str,
    thread_id: str | None = None,
    close_thread: bool = False,
    mode: str = "pro",
    authuser: int | None = None,
    hl: str | None = None,
    gl: str | None = None,
):
    if not q.strip():
        raise HTTPException(400, "query is required")
    for name, value in (("hl", hl), ("gl", gl)):
        if value is not None and not LOCALE_CODE.fullmatch(value):
            raise HTTPException(400, f"{name} must be a language/region code such as 'en', 'ru' or 'pt-BR'")
    if mode not in ("fast", "pro"):
        raise HTTPException(400, "mode must be 'fast' or 'pro'")

    # Thread validation
    if thread_id:
        thread = active_threads.get(thread_id)
        if not thread:
            raise HTTPException(404, "thread not found or expired")
        if thread.busy:
            raise HTTPException(409, "thread is busy with another query")
        thread.busy = True
        thread.parked = False
    else:
        thread = None

    pq = PendingQuery(q.strip(), thread_id, mode=mode, authuser=authuser, hl=hl, gl=gl)

    # Create new thread if this is a new query
    if not thread_id:
        thread = Thread(pq.thread_id)
        thread.busy = True
        active_threads[pq.thread_id] = thread

    pending_queries[pq.query_id] = pq
    query_queue.append(pq)
    work_available.set()

    try:
        await asyncio.wait_for(pq.event.wait(), timeout=QUERY_TIMEOUT)
    except asyncio.TimeoutError:
        raise HTTPException(504, _extension_timeout_message())
    finally:
        pending_queries.pop(pq.query_id, None)
        try:
            query_queue.remove(pq)
        except ValueError:
            pass
        if thread:
            thread.busy = False
            thread.last_activity = time.monotonic()
        if close_thread and thread:
            if pq.result and not pq.result.get("error"):
                thread.parked = True
            else:
                active_threads.pop(pq.thread_id, None)
            close_queue.append(pq.thread_id)
            work_available.set()

    return {
        "query": pq.query,
        "query_id": pq.query_id,
        "thread_id": pq.thread_id,
        **(pq.result or {"markdown": "", "citations": [], "error": "no result"}),
    }


@app.get("/pending")
async def get_pending(request: Request, wait: float = 0, imagegen_visibility: bool = False,
                      imagegen_revision: str | None = None, imagegen_ack: bool = False):
    global last_poll_time, last_visibility_poll, last_imagegen_revision
    last_poll_time = time.monotonic()
    if imagegen_visibility:
        last_visibility_poll = last_poll_time
        if imagegen_revision and re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}", imagegen_revision):
            last_imagegen_revision = (last_poll_time, imagegen_revision)

    # Long-poll: hold the request until there is work or `wait` runs out.
    # A worker the browser suspended mid-poll has dropped the connection, so
    # nothing is handed to it.
    deadline = last_poll_time + min(max(wait, 0.0), PENDING_MAX_WAIT)
    while True:
        work_available.clear()
        if query_queue or _next_image_query(imagegen_visibility, imagegen_ack) or close_queue:
            break
        remaining = deadline - time.monotonic()
        if remaining <= 0 or await request.is_disconnected():
            break
        try:
            await asyncio.wait_for(work_available.wait(), timeout=min(remaining, 1.0))
        except asyncio.TimeoutError:
            pass
    if await request.is_disconnected():
        return {"query_id": None, "query": None, "close_threads": []}
    last_poll_time = time.monotonic()

    # Drain close_queue
    threads_to_close = []
    while close_queue:
        threads_to_close.append(close_queue.popleft())

    # Text queries take priority
    if query_queue:
        pq = query_queue.popleft()
        return {
            "query_id": pq.query_id,
            "query": pq.query,
            "thread_id": pq.thread_id,
            "type": pq.query_type,
            "pipeline": "text",
            "mode": pq.mode,
            "authuser": pq.authuser,
            "hl": pq.hl,
            "gl": pq.gl,
            "close_threads": threads_to_close,
        }

    # Then image generation queries
    iq = _next_image_query(imagegen_visibility, imagegen_ack)
    if iq is not None:
        if imagegen_ack:
            # Keep the offer until receipt. Only the current ticket may start Google.
            iq.ticket = uuid.uuid4().hex
            # Only verified clients block the Google click until /image_receipt
            # has accepted "submitting". Never retry an unknown client's work.
            iq.submit_gate = imagegen_revision == "2.12.12"
            iq.offered_until = time.monotonic() + IMAGE_OFFER_TTL
            iq.stage = "offered"
        else:
            image_queue.remove(iq)
            iq.stage = "legacy"
            iq.accepted.set()
        return {
            "query_id": iq.query_id,
            **({"ticket": iq.ticket} if iq.ticket else {}),
            "query": iq.prompt,
            "pipeline": "image",
            "visibility": iq.visibility,
            "close_threads": threads_to_close,
        }

    return {
        "query_id": None,
        "query": None,
        "close_threads": threads_to_close,
    }


@app.post("/result/{query_id}")
async def post_result(query_id: str, payload: ResultPayload):
    pq = pending_queries.get(query_id)
    if not pq:
        raise HTTPException(404, "query not found or expired")

    pq.result = payload.model_dump()
    pq.event.set()
    return {"status": "ok"}


# --- Image generation pipeline ---


class ImageReceipt(BaseModel):
    ticket: str
    stage: Literal["accepted", "submitting", "capturing", "delivering", "captcha"]


@app.post("/image_receipt/{query_id}")
async def image_receipt(query_id: str, receipt: ImageReceipt):
    iq = pending_image_queries.get(query_id)
    if not iq or iq.event.is_set():
        raise HTTPException(404, "image query no longer active")
    if not iq.ticket or receipt.ticket != iq.ticket:
        raise HTTPException(409, "image offer superseded")
    if not iq.accepted.is_set():
        if receipt.stage != "accepted" or time.monotonic() >= iq.offered_until:
            raise HTTPException(409, "image offer expired")
        image_queue.remove(iq)
        iq.accepted.set()
        iq.stage = "accepted"
    elif receipt.stage != "accepted":
        iq.stage = receipt.stage
        iq.progress.set()
    return {"status": "ok"}


@app.get("/generate_image")
async def generate_image_legacy(prompt: str):
    return await generate_image(prompt, "auto")


@app.get("/generate_image/{visibility}")
async def generate_image(prompt: str, visibility: ImageVisibility):
    if not prompt.strip():
        raise HTTPException(400, "prompt is required")
    if visibility != "auto" and (
        last_visibility_poll is None or time.monotonic() - last_visibility_poll > EXTENSION_RECENT_POLL_THRESHOLD
    ):
        raise HTTPException(503, "image_tab_visibility_unsupported: reload the updated Google AI Mode extension")

    iq = PendingImageQuery(prompt.strip(), visibility)
    pending_image_queries[iq.query_id] = iq
    image_queue.append(iq)
    work_available.set()

    deadline = time.monotonic() + IMAGE_QUERY_TIMEOUT
    try:
        while True:
            await asyncio.wait_for(iq.accepted.wait(), timeout=min(IMAGE_PICKUP_TIMEOUT, max(0.0, deadline - time.monotonic())))
            if not iq.submit_gate:
                break
            try:
                await asyncio.wait_for(iq.progress.wait(), timeout=min(IMAGE_PREPARE_TIMEOUT, max(0.0, deadline - time.monotonic())))
                break
            except asyncio.TimeoutError:
                # The receipt handler and this transition run on the same loop.
                # Check once more at the deadline, then fence the old ticket
                # before making a single replacement available, with no await.
                if iq.progress.is_set() or iq.event.is_set() or iq.stage != "accepted":
                    break
                if iq.recovered or time.monotonic() >= deadline:
                    raise HTTPException(503, "image_preparation_timeout: браузер не подготовил Холст, запрос не отправлен")
                iq.recovered = True
                iq.accepted.clear()
                iq.ticket = uuid.uuid4().hex
                iq.offered_until = 0.0
                iq.stage = "queued"
                image_queue.append(iq)
                work_available.set()
        await asyncio.wait_for(iq.event.wait(), timeout=max(0.0, deadline - time.monotonic()))
    except asyncio.TimeoutError:
        if not iq.accepted.is_set():
            raise HTTPException(503, f"image_not_picked_up ({iq.stage}): запрос не передан в Google")
        raise HTTPException(504, f"image_result_timeout ({iq.stage}): проверьте историю Холста до повтора")
    finally:
        pending_image_queries.pop(iq.query_id, None)
        try:
            image_queue.remove(iq)
        except ValueError:
            pass

    result = iq.result or {}
    if result.get("error"):
        raise HTTPException(502, result["error"])

    images = result.get("images", [])
    if not images:
        raise HTTPException(502, "no image generated")

    # Return the first image as raw bytes
    data_url = images[0]
    # Parse "data:image/png;base64,..." format
    if "," in data_url:
        header, b64_data = data_url.split(",", 1)
        content_type = header.split(":")[1].split(";")[0] if ":" in header else "image/png"
    else:
        b64_data = data_url
        content_type = "image/png"

    return Response(content=base64.b64decode(b64_data), media_type=content_type)


@app.post("/image_result/{query_id}")
async def post_image_result(query_id: str, payload: ImageResultPayload, request: Request):
    iq = pending_image_queries.get(query_id)
    if not iq:
        raise HTTPException(404, "image query not found or expired")

    if not iq.accepted.is_set() or (iq.ticket and request.headers.get("x-imagegen-ticket") != iq.ticket):
        raise HTTPException(409, "image query not owned by this receiver")
    if iq.event.is_set():
        return {"status": "ok"}
    iq.progress.set()
    iq.result = payload.model_dump()
    iq.event.set()
    return {"status": "ok"}


@app.delete("/thread/{thread_id}")
async def delete_thread(thread_id: str):
    thread = active_threads.pop(thread_id, None)
    if not thread:
        raise HTTPException(404, "thread not found or expired")
    close_queue.append(thread_id)
    work_available.set()
    return {"status": "ok"}
