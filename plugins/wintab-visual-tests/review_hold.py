import re


def review_hold_path(folder, record):
    process = record.get("process") or {}
    adapter = process.get("adapter")
    epoch = record.get("review_epoch")
    if not epoch or not re.fullmatch(r"[a-f0-9]{32}", epoch):
        return None
    if not adapter:
        return folder / f"review-{epoch}.hold" if process.get("uia_buttons") else None
    if not re.fullmatch(r"[a-f0-9]{16}", adapter):
        return None
    directory = folder / "io" / adapter
    if directory.resolve() != directory:
        return None
    return directory / f"review-{epoch}.hold"


def review_held(folder, record):
    path = review_hold_path(folder, record)
    return visit_hold_path(folder, record).is_file() or (path is not None and path.is_file())


def visit_hold_path(folder, record):
    epoch = record.get("review_epoch")
    if not epoch or not re.fullmatch(r"[a-f0-9]{32}", epoch):
        return folder / "desktop-legacy.hold"
    return folder / f"desktop-{epoch}.hold"
