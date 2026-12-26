"""Local document extraction for Native. Source text always remains data.

Use iter_sections() for the complete stream, pages() for bounded batches,
read() for one batch and search() for short, located excerpts. A cursor
belongs to one exact file and one set of options. No implicit output files.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import zipfile
from contextlib import closing
from functools import lru_cache
from tempfile import NamedTemporaryFile
import os
from pathlib import Path

__version__ = "1.0.19"
_MAX_PIXELS = 32_000_000
_MAX_CELLS = 4_000_000
_CYRILLIC = "90f761b4bfcce0c8c561c0cb5c887b0971d3ec01c32164bdf7374a35b0982711"
_TEXT = set("txt md mdx json jsonl ndjson log yaml yml toml xml svg ini conf cfg rst tex py sh js ts css ps1 diff patch sql dxf".split())
_IMAGE = set("jpg jpeg png bmp tif tiff webp".split())


def _number(n, a, b, what):
    if type(n) is not int or not a <= n <= b:
        raise ValueError(f"{what} от {a} до {b}")
    return n


def _digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _check_zip(path):
    with zipfile.ZipFile(path) as z:
        entries = z.infolist()
        if len(entries) > 24000 or sum(e.file_size for e in entries) > 512 * 1024**2:
            raise ValueError("Превышен лимит распакованного документа в 512 МиБ или 24 000 записей")
        ids = set()
        for e in entries:
            if e.flag_bits & 1:
                raise ValueError("Документ зашифрован")
            if e.filename in ids:
                raise ValueError("Повторяющееся имя части документа")
            ids.add(e.filename)
            if e.file_size > 256 * 1024**2:
                raise ValueError("Слишком большая часть документа")


def _path(file):
    raw = str(file)
    if not raw.strip() or "://" in raw or raw.startswith(("\\\\", "//")):
        raise ValueError("Укажите путь к локальному файлу")
    p = Path(file).resolve(strict=True)
    if not p.is_file():
        raise ValueError("Нужен файл")
    if p.stat().st_size > 256 * 1024**2:
        raise ValueError("Файл больше 256 МиБ. Примените профильную библиотеку с постраничным чтением")
    return p


def _selection(value, *, names=False):
    if value is None:
        return None
    if isinstance(value, (str, int)):
        value = [value]
    vals = tuple(dict.fromkeys(value))
    if not vals:
        raise ValueError("Получен пустой список страниц или листов")
    if names:
        if not all(isinstance(s, str) and s for s in vals):
            raise TypeError("В sheets передайте имена листов")
    else:
        for v in vals:
            _number(v, 1, 1_000_000, "Номер страницы")
    return vals


def _indices(count, selected):
    if selected is None:
        return range(1, count + 1)
    if any(i > count for i in selected):
        raise IndexError(f"Страниц или кадров в файле {count}")
    return selected


def _section(label, text, **fields):
    return {"label": label, "text": text, **fields}


def _escape(value):
    if value is None:
        return ""
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")


def _row(values):
    return "| " + " | ".join(_escape(v) for v in values) + " |"


def _col(idx):
    result = ""
    while idx:
        idx, r = divmod(idx - 1, 26)
        result = chr(65 + r) + result
    return result


def _rows(rows, label, *, first=1, **fields):
    # Limit the peak even with incorrect worksheet dimensions. Keep indices.
    cells = 0
    seen = False
    for index, row in enumerate(rows, first):
        cells += len(row)
        if cells > _MAX_CELLS or index - first > 1_048_575:
            raise ValueError(f"Превышен предел чтения листа «{label}». Уточните диапазон через библиотеку таблиц")
        parts = [f"{_col(i)}={_escape(v)}" for i, v in enumerate(row, 1) if v is not None and v != ""]
        if parts:
            seen = True
            yield _section(f"{label} · строка {index}", " | ".join(parts), row=index, **fields)
    if not seen:
        yield _section(label, "", empty=True, **fields)


def _sheets(names, selected):
    if selected is None:
        return names
    missing = [s for s in selected if s not in names]
    if missing:
        raise KeyError("Нет листа " + ", ".join(missing))
    return selected


def _xlsx(p, selected, formulas):
    from openpyxl import load_workbook
    wb = load_workbook(p, read_only=True, data_only=not formulas, keep_links=False, keep_vba=False)
    try:
        for name in _sheets(wb.sheetnames, selected):
            sheet = wb[name]
            if not hasattr(sheet, "iter_rows"):
                yield _section(f"Лист {name}", "", sheet=name, note="Лист диаграммы")
                continue
            # Ignore a stale bounding rectangle from an exporting application.
            sheet.reset_dimensions()
            yield from _rows(sheet.iter_rows(values_only=True), "Лист " + name, sheet=name,
                             visibility=sheet.sheet_state, formulas=formulas)
    finally:
        wb.close()


def _calamine(p, selected):
    from python_calamine import CalamineWorkbook
    with CalamineWorkbook.from_path(str(p)) as wb:
        for name in _sheets(wb.sheet_names, selected):
            sheet = wb.get_sheet_by_name(name)
            if sheet.height * sheet.width > _MAX_CELLS:
                raise ValueError("Слишком большая таблица. Выберите нужный диапазон отдельно")
            start = sheet.start or (0, 0)
            rows = sheet.to_python(skip_empty_area=True)
            yield from _rows(([None] * start[1] + list(r) for r in rows), "Лист " + name,
                             first=start[0] + 1, sheet=name, formulas=False)


def _word(p):
    # Word stores deleted runs separately. Only the visible current text,
    # in paragraph/table order, goes into the representation.
    from defusedxml import ElementTree as et
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

    def paragraphs(node):
        for ch in node:
            if ch.tag in (ns+"p", ns+"tbl"):
                yield ch
            elif ch.tag in (ns+"sdt", ns+"sdtContent", ns+"ins", ns+"customXml", ns+"moveTo"):
                yield from paragraphs(ch)

    def run(el):
        if el.tag in (ns+"del", ns+"moveFrom", ns+"instrText", ns+"delText"):
            return ""
        if el.tag == ns+"t":
            return el.text or ""
        if el.tag == ns+"tab":
            return "\t"
        if el.tag in (ns+"br", ns+"cr"):
            return "\n"
        return "".join(run(c) for c in el)

    def table(node):
        rows = []
        for tr in node.findall(ns+"tr"):
            values = []
            for tc in tr.findall(ns+"tc"):
                values.append("\n".join(run(b) if b.tag == ns+"p" else table(b) for b in paragraphs(tc)))
            rows.append(values)
        width = max(map(len, rows), default=0)
        if not width:
            return ""
        rows = [_row(r+[""]*(width-len(r))) for r in rows]
        # Synthetic labels avoid treating row one as an inferred column header.
        return "\n".join([_row([_col(i+1) for i in range(width)]), _row(["---"]*width), *rows])

    with zipfile.ZipFile(p) as doc:
        extra = sorted(n for n in doc.namelist() if re.fullmatch(r"word/(?:header|footer)\d+\.xml", n))
        for name in ["word/document.xml", *extra]:
            root = et.fromstring(doc.read(name), forbid_dtd=True)
            base = root.find(ns+"body") if name == "word/document.xml" else root
            if base is None:
                raise ValueError("В документе Word не найден основной текст")
            prefix = "" if base is not root else Path(name).stem + " · "
            para = tab = 0
            for block in paragraphs(base):
                if block.tag == ns+"p":
                    para += 1
                    text = run(block)
                    if text.strip():
                        style = block.find(ns+"pPr/"+ns+"pStyle")
                        style = "" if style is None else style.get(ns+"val", "")
                        heading = re.fullmatch(r"(?:Heading|Заголовок)\s*([1-6])", style, re.I)
                        if heading:
                            text = "#"*int(heading[1]) + " " + text
                        yield _section(f"{prefix}Абзац {para}", text, part=name, paragraph=para)
                else:
                    tab += 1
                    yield _section(f"{prefix}Таблица {tab}", table(block), part=name, table=tab)


def _slides(p, selected):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    def plain(shapes):
        for shape in shapes:
            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                yield from plain(shape.shapes)
            elif shape.has_table:
                for row in shape.table.rows:
                    yield _row([c.text for c in row.cells])
            elif shape.has_text_frame and shape.text.strip():
                yield shape.text
    deck = Presentation(str(p))
    for idx in _indices(len(deck.slides), selected):
        yield _section(f"Слайд {idx}", "\n\n".join(plain(deck.slides[idx-1].shapes)), slide=idx)


@lru_cache(maxsize=1)
def _recognizer():
    import rapidocr as r
    models = Path(r.__file__).parent/"models"
    weights = Path(__file__).with_name("ru-ocr.onnx")
    det = models/"PP-OCRv6_det_small.onnx"
    cls = models/"ch_ppocr_mobile_v2.0_cls_mobile.onnx"
    if not weights.is_file() or _digest(weights) != _CYRILLIC or not det.is_file() or not cls.is_file():
        raise FileNotFoundError("Локальные модели OCR отсутствуют или изменены. Проверьте набор Native для документов")
    return r.RapidOCR(params={
        "Global.log_level":"error", "Det.model_path":str(det), "Cls.model_path":str(cls),
        "Rec.model_path":str(weights), "Rec.lang_type":r.LangRec.CYRILLIC,
        "Rec.ocr_version":r.OCRVersion.PPOCRV5, "Rec.model_type":r.ModelType.MOBILE,
        "EngineConfig.onnxruntime.intra_op_num_threads":2, "EngineConfig.onnxruntime.inter_op_num_threads":1
    })


def _ocr(image, label, **place):
    if image.width * image.height > _MAX_PIXELS:
        raise ValueError("Изображение больше 32 млн пикселей. Сначала выберите фрагмент")
    result = _recognizer()(image.convert("RGB"))
    scores = [] if result.scores is None else [round(float(v), 4) for v in result.scores]
    text = "\n".join(result.txts or ())
    yield _section(label, text, **place, extraction="ocr", lines=len(scores),
                   min_score=min(scores, default=None), empty=not bool(text))


def _pdf(p, selected, ocr):
    import pymupdf
    from PIL import Image
    with pymupdf.open(str(p), filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("PDF требует пароля")
        for idx in _indices(len(doc), selected):
            page = doc.load_page(idx-1)
            text = page.get_text("text", sort=True) if ocr != "always" else ""
            if ocr != "off" and not text.strip():
                # Render huge electrical drawings at a safe resolution.
                w, h = page.rect.width, page.rect.height
                scale = min(2.5, 3200/max(1,w,h))
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB, alpha=False)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                yield from _ocr(img, f"Страница {idx}", page=idx)
            else:
                yield _section(f"Страница {idx}", text, page=idx, extraction="text", empty=not bool(text.strip()))


def _images(p, selected, ocr):
    from PIL import Image, ImageOps
    if ocr == "off":
        raise ValueError("Для локального распознавания укажите ocr='auto'")
    with Image.open(p) as image:
        for idx in _indices(getattr(image, "n_frames", 1), selected):
            image.seek(idx-1)
            if image.width * image.height > _MAX_PIXELS:
                raise ValueError("Слишком большой кадр")
            yield from _ocr(ImageOps.exif_transpose(image), f"Кадр {idx}", frame=idx)


def _text(p, ext, encoding):
    if ext in ("html","htm","xhtml"):
        from bs4 import BeautifulSoup
        from markdownify import markdownify
        soup = BeautifulSoup(p.read_text(encoding=encoding), "html.parser")
        for el in soup(["script","style","noscript","template","iframe","object","embed","link","img","svg"]):
            el.decompose()
        for el in soup.find_all(True):
            el.attrs = {}
        yield _section("Текст HTML", markdownify(str(soup), heading_style="ATX",strip=["a"]))
    elif ext in ("csv","tsv"):
        with p.open(encoding=encoding,newline="") as f:
            sample = f.read(8192)
            f.seek(0)
            try:
                delim = "\t" if ext=="tsv" else csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
            except csv.Error:
                delim = "\t" if ext=="tsv" else ","
            yield from _rows(csv.reader(f,delimiter=delim,strict=True), "Таблица")
    elif ext=="rtf":
        from striprtf.striprtf import rtf_to_text
        yield _section("Текст RTF", rtf_to_text(p.read_text("latin1")))
    elif ext=="eml":
        from email import policy
        from email.parser import BytesParser
        m = BytesParser(policy=policy.default).parsebytes(p.read_bytes())
        yield _section("Заголовок письма", "\n".join(f"{k}: {m[k]}" for k in ("From","To","Subject","Date") if m[k]))
        for i, part in enumerate(m.walk(),1):
            if part.is_attachment():
                yield _section("Вложение", part.get_filename() or part.get_content_type(), index=i)
            elif part.get_content_type()=="text/plain":
                yield _section("Письмо",part.get_content(),index=i)
    elif ext in _TEXT:
        with p.open(encoding=encoding,newline="") as f:
            first = 1
            buf = []
            for i,line in enumerate(f,1):
                buf.append(line)
                if len(buf)==64:
                    yield _section(f"Строки {first}–{i}", "".join(buf), first_line=first, last_line=i)
                    buf.clear()
                    first = i + 1
            if buf:
                yield _section(f"Строки {first}–{i}", "".join(buf), first_line=first, last_line=i)
    else:
        raise ValueError(f"Формат .{ext} не поддерживается. Подберите библиотеку через catalog")


def iter_sections(file, *, pages=None, sheets=None, ocr="off", encoding="utf-8-sig", formulas=True):
    """Yield located blocks lazily. Office files are opened without macros or link refresh."""
    p = _path(file)
    ext = p.suffix.lower().lstrip(".")
    selected = _selection(pages)
    chosen = _selection(sheets,names=True)
    if selected is not None and ext not in {"pdf","pptx",*_IMAGE}:
        raise ValueError("Номера страниц применимы только к PDF, PPTX и изображениям")
    if chosen is not None and ext not in {"xlsx","xlsm","xls","xlsb","ods"}:
        raise ValueError("Листы доступны только для таблиц")
    if ocr not in ("off","auto","always"):
        raise ValueError("Выберите ocr='off', 'auto' или 'always'")
    if type(formulas) is not bool:
        raise TypeError("formulas должен быть True или False")
    if ext in ("xlsx","xlsm","xlsb","docx","pptx","ods"):
        _check_zip(p)
    if ext=="pdf":
        yield from _pdf(p,selected,ocr)
    elif ext in ("xlsx","xlsm"):
        yield from _xlsx(p,chosen,formulas)
    elif ext in ("xls","xlsb","ods"):
        yield from _calamine(p,chosen)
    elif ext=="docx":
        yield from _word(p)
    elif ext=="pptx":
        yield from _slides(p,selected)
    elif ext in _IMAGE:
        yield from _images(p,selected,ocr)
    else:
        yield from _text(p,ext,encoding)


def _snapshot(path):
    st = path.stat()
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns


def _key(path, options, digest):
    scope = json.dumps([__version__,str(path),digest,options],sort_keys=True,ensure_ascii=False)
    return hashlib.sha256(scope.encode("utf8")).hexdigest()


def _batches(file, limit, cursor, options):
    _number(limit, 256, 32768, "Длина ответа в символах")
    p = _path(file)
    before = _snapshot(p)
    digest = _digest(p)
    rev = _key(p,options,digest)
    if cursor is not None:
        if not isinstance(cursor,dict) or set(cursor)!={"source","index","offset"} or cursor["source"]!=rev:
            raise ValueError("Продолжение относится к другому файлу, версии или параметрам")
        start = _number(cursor["index"],0,2**31,"Номер блока")
        offset = _number(cursor["offset"],0,2**31,"Смещение")
    else:
        start = offset = 0
    def batch(parts, continuation):
        if _snapshot(p)!=before:
            raise OSError("Документ изменился во время чтения")
        return {"file":p.name,"sha256":digest,"parts":parts,"next":continuation}
    result = []
    size = 0
    with closing(iter_sections(p,**options)) as stream:
        for index, section in enumerate(stream):
            if index < start:
                continue
            t = section["text"]
            if offset and offset>=len(t):
                raise ValueError("Смещение за границей блока")
            while True:
                if size>=limit or len(result)>=40:
                    yield batch(result,{"source":rev,"index":index,"offset":offset})
                    size = 0
                    result = []
                end = min(len(t), offset+limit-size)
                result.append({**section,"text":t[offset:end],"index":index,"start":offset,"end":end})
                size += end-offset
                if end>=len(t):
                    offset = 0
                    break
                offset = end
    if cursor is not None and not result:
        raise IndexError("Продолжение за концом документа")
    yield batch(result,None)


def batches(file, *, limit=4096,cursor=None,**options):
    """Single-pass iteration, including OCR. limit counts Unicode text, not metadata."""
    yield from _batches(file,limit,cursor,options)


def read(file, *, limit=4096,cursor=None,**options):
    """Read one batch. For many batches reuse batches() in the live session."""
    with closing(batches(file,limit=limit,cursor=cursor,**options)) as stream:
        return next(stream)


def search(file, query, *, limit=6, context=90, **options):
    """Case-insensitive literal search. Results are located, not whole documents."""
    _number(limit,1,40,"Число совпадений")
    _number(context,0,512,"Размер отрывка")
    if not isinstance(query,str) or not 1<=len(query)<=256:
        raise ValueError("Нужна строка поиска длиной от 1 до 256 символов")
    # Many office PDFs substitute non-breaking spaces. Match an ordinary
    # separator without normalising extracted text or changing offsets.
    needle = re.compile(re.escape(query).replace(r"\ ",r"[ \u00a0\u202f]"),re.I)
    hits = []
    p = _path(file)
    before = _snapshot(p)
    more = False
    with closing(iter_sections(p,**options)) as stream:
        for i,section in enumerate(stream):
            text = section["text"]
            for match in needle.finditer(text):
                if len(hits)>=limit:
                    more = True
                    break
                a, b = match.span()
                hits.append({**section,"index":i,"start":a,"end":b,"text":text[max(0,a-context):b+context]})
            if more:
                break
    if _snapshot(p)!=before:
        raise OSError("Документ изменился во время поиска")
    return {"file":p.name,"hits":hits,"more":more}


def write_markdown(file,target,**options):
    """Explicit export, never replace an existing file. No network or model calls."""
    p = _path(file)
    dest = Path(target)
    if dest.suffix.lower()!=".md" or dest.resolve()==p:
        raise ValueError("Выберите новый .md для результата")
    snapshot = _snapshot(p)
    digest = _digest(p)
    count = 0
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(str(dest))
    # The export becomes visible only after a complete successful pass.
    pending = None
    try:
        with NamedTemporaryFile("w",dir=dest.parent,prefix=".native-",suffix=".part",
                                encoding="utf8",newline="\n",delete=False) as out:
            pending = Path(out.name)
            out.write("# "+p.name+"\n\nSHA-256 · "+digest+"\n")
            for section in iter_sections(p,**options):
                out.write("\n## "+section["label"]+"\n\n"+section["text"]+"\n")
                count+=1
            if _snapshot(p)!=snapshot:
                raise OSError("Документ изменился во время преобразования")
            out.flush()
            os.fsync(out.fileno())
        if os.name=="nt":
            pending.rename(dest)  # atomic, fails if the target now exists
            pending = None
        else:
            os.link(pending,dest)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
    return {"file":dest.name,"source_sha256":digest,"sections":count,"bytes":dest.stat().st_size}


@lru_cache(maxsize=1)
def _embedder():
    # The optional model is installed once with a pinned revision. Pass its
    # physical location, never trust a download URL read from a document.
    import fastembed
    cache = Path(__file__).resolve().parents[3]/"models"/"fastembed"
    snapshot = (cache/"models--Qdrant--paraphrase-multilingual-MiniLM-L12-v2-onnx-Q"/
                "snapshots"/"faf4aa4225822f3bc6376869cb1164e8e3feedd0")
    weights = snapshot/"model_optimized.onnx"
    if not weights.is_file() or _digest(weights)!="634d0f66c29dc934c8fa72b8a4fe91dd4d420a22f1d82a241058d4316e659a99":
        raise FileNotFoundError("Нет проверенной модели поиска. Установите данные MiniLM или используйте method='text'")
    return fastembed.TextEmbedding(
        model_name="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        local_files_only=True, specific_model_path=str(snapshot), cache_dir=str(cache),
        threads=2, providers=["CPUExecutionProvider"]
    )


class Index:
    """Explicit in-session index. Reuse one instance across Native Python calls.

    Text mode uses character n-grams. Semantic mode deliberately loads the
    reviewed CPU model and requires the optional model data. No remote fallback.
    """
    def __init__(self, files, *, method="text", max_parts=25_000, **options):
        if method not in ("semantic","text"):
            raise ValueError("Выберите method='text' или 'semantic'")
        self.method = method
        self.options = options
        if isinstance(files,(str,Path)):
            files = [files]
        self.paths = list(dict.fromkeys(_path(f) for f in files))
        if not 1 <= len(self.paths) <= 500:
            raise ValueError("Выберите от 1 до 500 документов")
        self.max_parts = _number(max_parts,1,100_000,"Число фрагментов")
        self.sources = {}
        self._chunks = []
        self._model = None
        self._matrix = None
        self._positions = {}
        self.refresh()

    def _fragments(self, path, source, available):
        parts = []
        with closing(iter_sections(path,**self.options)) as stream:
            for i, entry in enumerate(stream):
                text = entry["text"]
                width = 300 if self.method=="semantic" else 800
                for start in range(0,len(text),width-50):
                    piece = text[start:start+width]
                    if piece.strip():
                        if len(parts)>=available:
                            raise ValueError("Превышен предел объёма индекса. Уточните список документов, номера страниц или листов")
                        parts.append({**entry,"file":path.name,"sha256":source,"index":i,"start":start,
                                      "end":start+len(piece),"text":piece})
                    if start+width>=len(text):
                        break
        return parts

    def refresh(self):
        # Verify file content rather than treating an identical timestamp as a hit.
        # A failed refresh leaves the previous snapshot intact.
        fresh = {}
        changed = []
        chunks = []
        for f in self.paths:
            stamp = _snapshot(f)
            digest = _digest(f)
            old = self.sources.get(f)
            if old and digest==old[0]:
                rows = old[2]
            else:
                rows = self._fragments(f,digest,self.max_parts-len(chunks))
                changed.append(f.name)
            if stamp!=_snapshot(f):
                raise OSError("Исходник изменился при построении индекса")
            fresh[f] = (digest,stamp,rows)
            chunks.extend(rows)
            if len(chunks)>self.max_parts:
                raise ValueError("Слишком много фрагментов")
        if not chunks:
            raise ValueError("Нет текста для поиска. Проверьте выбранные страницы и режим OCR")
        embedded = 0
        if changed:
            texts = [chunk["text"] for chunk in chunks]
            if self.method=="text":
                from sklearn.feature_extraction.text import TfidfVectorizer
                model = TfidfVectorizer(analyzer="char_wb",ngram_range=(2,5),sublinear_tf=True,max_features=160_000)
                matrix = model.fit_transform(texts)
            else:
                import numpy as np
                model = _embedder()
                # Reuse unchanged passages across files and revisions without
                # holding a second copy of the old matrix after the refresh.
                known = self._positions
                unseen = list(dict.fromkeys(t for t in texts if t not in known))
                embedded = len(unseen)
                added = dict(zip(unseen,model.embed(unseen,batch_size=16),strict=True)) if unseen else {}
                matrix = np.vstack([self._matrix[known[t]] if t in known else added[t] for t in texts])
                self._positions = {t:i for i,t in enumerate(texts)}
            self._chunks, self._model, self._matrix = chunks,model,matrix
        self.sources = fresh
        self.last_refresh = {"reparsed":changed,"files":len(fresh),"parts":len(chunks),"embedded":embedded}
        return self.last_refresh.copy()

    def search(self, query, *, limit=5, min_score=0.0):
        """Return ranked fragments. Scores express similarity, never a factual guarantee."""
        _number(limit,1,20,"Число фрагментов")
        if not isinstance(query,str) or not query.strip() or len(query)>1024:
            raise ValueError("Нужен запрос до 1024 символов")
        if not isinstance(min_score,(float,int)) or not 0<=min_score<=1:
            raise ValueError("min_score должен быть от 0 до 1")
        if any(_snapshot(f)!=item[1] for f,item in self.sources.items()):
            raise RuntimeError("Изменился источник. Вызовите refresh() перед поиском")
        if self.method=="text":
            vec = self._model.transform([query])
        else:
            vec = list(self._model.query_embed(query))
        from sklearn.metrics.pairwise import cosine_similarity
        scores = cosine_similarity(vec,self._matrix)[0]
        order = (-scores).argsort(kind="stable")
        return [{**self._chunks[int(i)],"similarity":round(min(1.0,float(scores[i])),5)}
                for i in order[:limit] if scores[i]>0 and scores[i]>=min_score]
