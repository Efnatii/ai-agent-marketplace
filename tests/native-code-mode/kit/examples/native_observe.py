"""Bounded reads and batch status for MCP clients. No model or widget needed."""
from __future__ import annotations
import base64
import hashlib
import re
import uuid
from native_client import checked, link

GROUPS = {
    "pending": {"running", "stopping"},
    "succeeded": {"completed", "no_matches"},
    "failed": {"failed", "error", "timeout", "cancelled"},
    "unknown": {"unknown", "unavailable"},
}

async def observe(client, jobs, wait_ms=0, wait_for="any"):
    """Return the original MCP result. A mixed outcome legitimately has isError=True."""
    ids = [str(uuid.UUID(str(job))) for job in jobs]
    if not 1 <= len(ids) <= 32 or len(set(ids)) != len(ids):
        raise ValueError("Use 1–32 distinct job IDs from this connection")
    if type(wait_ms) is not int or not 0 <= wait_ms <= 15000 or wait_for not in ("any","all"):
        raise ValueError("Invalid wait options")
    result = await client.call_tool("js", dict(title="Проверить запуски", job_ids=ids,
        wait_ms=wait_ms, wait_for=wait_for, output_format="raw"))
    data = result.structuredContent or {}
    rows = data.get("jobs")
    if not isinstance(rows, list):
        checked(result)
        raise ValueError("The server did not return status records")
    if [row.get("job_id") for row in rows] != ids:
        raise ValueError("Unexpected jobs or order")
    if any(row.get("state") not in set.union(*GROUPS.values()) for row in rows):
        raise ValueError("Unknown state")
    for key, states in GROUPS.items():
        if type(data.get(key)) is not int or data[key] != sum(row["state"] in states for row in rows):
            raise ValueError("Inconsistent status totals")
    if bool(result.isError) != bool(data["failed"] or data["unknown"]):
        raise ValueError("Inconsistent status flag")
    return result

async def read_window(client, terminal, name="stdout", *, offset=None, length=1024):
    """Return (bytes, offset, raw_result). Omit offset to read the tail.
    This checks identity, receipt and boundaries. Use stream() for full SHA-256 verification."""
    data = terminal.structuredContent or {}
    if data.get("state") not in ("completed","failed","cancelled","timeout") or data.get("output_available") is False:
        raise ValueError("A terminal job with accessible output is required")
    if name not in ("stdout","stderr") or type(length) is not int or not 1 <= length <= 32768:
        raise ValueError("Invalid stream or length")
    job = str(uuid.UUID(data["job_id"]))
    receipt = data["streams"][name]
    size, digest = receipt["bytes"],receipt["sha256"]
    if type(size) is not int or size<0 or not re.fullmatch("[0-9a-f]{64}",digest):
        raise ValueError("Invalid receipt")
    if offset is None:
        options = dict(tail_bytes=length)
        offset = max(0, size-length)
    elif type(offset) is int and 0 <= offset <= size:
        options = dict(offset=offset, limit_bytes=length)
    else:
        raise ValueError("Invalid offset")
    raw = checked(await client.call_tool("js",dict(title="Прочитать фрагмент "+name,job_id=job,
        stream=name,output_format="raw",preview=False,**options)))
    page = link(raw,name)
    end = min(size, offset+length)
    expected = dict(offset=offset,bytes=size,sha256=digest,next_offset=end if end<size else None)
    if any(k not in page or page[k]!=v or type(page[k]) is not type(v) for k,v in expected.items()):
        raise ValueError("Wrong source or page boundaries")
    if page.get("job_id",job)!=job or page.get("stream",name)!=name:
        raise ValueError("Wrong stream")
    value=page.get("base64")
    if not isinstance(value,str) or len(value)>43692:
        raise ValueError("Invalid payload")
    body=base64.b64decode(value,validate=True)
    if len(body)!=end-offset or base64.b64encode(body).decode("ascii")!=value:
        raise ValueError("Non-canonical or incomplete window")
    if not offset and end==size and hashlib.sha256(body).hexdigest()!=digest:
        raise ValueError("SHA-256 mismatch")
    return body,offset,raw

async def search(client, query="", *, language=None, limit=6, offset=0, manager=False):
    """Read installed options without importing third-party code or changing the profile."""
    options=dict(query=query,limit=limit,offset=offset,manager=manager)
    if language is not None:
        options["language"]=language
    result=checked(await client.call_tool("js",dict(title="Подобрать установленные пакеты",
        catalog=options,output_format="raw")))
    data=result.structuredContent or {}
    rows=data.get("items")
    if not isinstance(rows,list) or data.get("offset")!=offset or len(rows)>limit or type(data.get("total")) is not int:
        raise ValueError("Unexpected catalog response")
    count=max(0,min(limit,data["total"]-offset))
    if len(rows)!=count or data["next_offset"]!=(offset+count if offset+count<data["total"] else None):
        raise ValueError("Incomplete catalog page")
    if language and any(row.get("language")!=language for row in rows):
        raise ValueError("Mixed package stores")
    return result
