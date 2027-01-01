"""Origin of P0. Read operator-selected files, never a path from an MCP argument.

The receipt is portable and names the comparison that actually ran. A receipt
does not assert the engineering relevance of the selection or confirm a decision.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import re
from zipfile import ZipFile, BadZipFile

from .common import ensure, fields, integer, digest, home, string

DOCUMENT = ('work', 'area', 'mode', 'rest', 'date', 'source', 'evidence', 'locator', 'lead', 'topic')
LIMIT = 64 * 1024**2
DEFAULT_FOLDER = 'sources'


def _file(name, expected, suffixes, limit):
    # The operator chooses roots before launching the server. Each name must be
    # a single regular file in exactly one of them. No out-of-root resolution.
    string(name, 255)
    ensure(not re.search(r'[<>:"/\\|?*\x00-\x1f]', name) and name == name.strip(' .')
           and not re.match(r'^(CON|AUX|NUL|PRN|LPT\d|COM\d)(\.|$)', name, re.I)
           and Path(name).suffix.lower() in suffixes, 'Укажите имя исходника без пути')
    roots = os.environ.get('MY_E3_SOURCES')
    folders = [Path(s) for s in roots.split(os.pathsep) if s] if roots else [home()/DEFAULT_FOLDER]
    paths = []
    for folder in folders:
        ensure(folder.is_absolute() and not folder.is_symlink() and not folder.is_junction(),
               'Проверьте MY_E3_SOURCES')
        path = folder / name
        if path.is_file():
            ensure(not path.is_symlink() and not path.is_junction()
                   and path.resolve().parent == folder.resolve(), 'Недопустимая ссылка на источник')
            paths.append(path)
    ensure(len(paths) == 1, 'Нужен один доступный исходник в sources или MY_E3_SOURCES · '+name)
    with paths[0].open('rb') as f:
        raw = f.read(limit + 1)
    ensure(len(raw) <= limit, 'Слишком большой исходник · '+name)
    ensure(sha256(raw).hexdigest() == expected, 'Изменился SHA-256 источника · '+name)
    return raw


def _literal(cell, i, name):
    if cell.data_type == 'f':
        # A constant label is source text, even without a cached cell value.
        # Never resolve a link, evaluate an expression or trust cached formulas.
        from openpyxl.formula import Tokenizer
        from openpyxl.formula.tokenizer import TokenizerError
        tokens = []
        if isinstance(cell.value, str):
            try:
                tokens = [t for t in Tokenizer(cell.value).items if t.type != 'WHITE-SPACE']
            except TokenizerError:
                pass
        if ([(t.type,t.subtype) for t in tokens] ==
                [('FUNC','OPEN'),('OPERAND','TEXT'),('SEP','ARG'),('OPERAND','TEXT'),('FUNC','CLOSE')]
                and tokens[0].value.upper() == 'HYPERLINK('):
            return tokens[3].value[1:-1].replace('""','"')
    ensure(cell.data_type not in ('f','e'), f'Формула или ошибка в поле {name} · строка {i}')
    return '' if cell.value is None else str(cell.value)


def _extra_literal(cell,i,name):
    """Read the fixed caption of a computed internal link. Never run or follow it."""
    if cell.data_type!='f':return _literal(cell,i,name)
    from openpyxl.formula import Tokenizer
    from openpyxl.formula.tokenizer import TokenizerError
    try:items=[t for t in Tokenizer(cell.value).items if t.type!='WHITE-SPACE']
    except TokenizerError:items=[]
    if (len(items)>=5 and items[0].value.upper()=='HYPERLINK(' and items[-1].value==')'
            and (items[-2].type,items[-2].subtype)==('OPERAND','TEXT')
            and (items[-3].type,items[-3].subtype)==('SEP','ARG')):
        depth=0
        for t in items[1:-3]:
            if t.subtype=='OPEN':depth+=1
            if t.subtype=='CLOSE':depth-=1
            if depth<0 or (depth==0 and t.type=='SEP'):break
        else:
            if depth==0:
                return items[-2].value[1:-1].replace('""','"')
    return _literal(cell,i,name)


def _book(reg, layout, *, observe=None, extra=None):
    fields(layout, ('header', 'columns', 'titles'), ('criteria',))
    n = integer(layout['header'], 1, 10000)
    cols, titles = layout['columns'], layout['titles']
    fields(cols, ('id', 'text'), DOCUMENT)
    fields(titles, tuple(cols))
    for k, col in cols.items():
        integer(col, 1, 256)
        string(titles[k], 1000)
    ensure(len(set(cols.values())) == len(cols), 'Нельзя совмещать столбцы источника')
    ensure(layout.get('criteria','unverified') in ('unverified','verbatim'), 'Неизвестный способ проверки критериев')
    extra=extra or {}
    ensure(isinstance(extra,dict) and len(extra)<=32,'Слишком много дополнительных полей')
    seen=set(cols.values())
    for key,spec in extra.items():
        string(key,60)
        fields(spec,('column','title'))
        number=integer(spec['column'],1,256)
        string(spec['title'],400)
        ensure(number not in seen and key not in set(cols)|{'row','id','reason','scope','groups'},'Поле повторяется')
        seen.add(number)
    meta = reg['source']
    raw = _file(meta['file'], meta['sha256'], {'.xlsx'}, LIMIT)
    from openpyxl import load_workbook
    from openpyxl.xml import DEFUSEDXML
    ensure(DEFUSEDXML, 'Вычислительной среде нужен defusedxml')
    with ZipFile(BytesIO(raw)) as archive:
        entries = archive.infolist()
        ensure(len(entries) < 12000 and sum(e.file_size for e in entries) <= LIMIT*6
               and len(entries) == len(set(archive.namelist())), 'Недопустимая структура XLSX')
    book = load_workbook(BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        ensure(meta['sheet'] in book.sheetnames, 'В книге нет указанного листа')
        sheet = book[meta['sheet']]
        # A stale dimension (common on third-party exporters) must not hide rows.
        sheet.reset_dimensions()
        rows = sheet.iter_rows(min_row=n, max_row=100001, max_col=max(seen))
        header = next(rows, ())
        ensure(header and all(header[j-1].value == titles[k] for k,j in cols.items()),
               'Заголовки или порядок столбцов книги изменены')
        ensure(all(header[spec['column']-1].value==spec['title'] for spec in extra.values()),
               'Заголовок дополнительного поля изменился')
        by_number = {r['row']:r for r in reg['records']}
        ensure(len(by_number) == len(reg['records']) and by_number and min(by_number) > n,
               'Проверьте номера исходных строк')
        found = set()
        source_ids = {}
        compared = []
        for i,row in enumerate(rows,n+1):
            ensure(i <= 100000, 'Книга превышает лимит строк. Уточните состав источника')
            key_cell = row[cols['id']-1]
            key = _literal(key_cell, i, 'id')
            if not key and i not in by_number:
                continue
            ensure(key, 'Пустой ID · строка '+str(i))
            ensure(key not in source_ids, 'Повтор ID в книге · строки '+str(source_ids.get(key))+' и '+str(i))
            source_ids[key] = i
            if observe is not None:
                obj={'row':i,'id':key}
                unsupported=[]
                for name,j in list(cols.items())+[(k,s['column']) for k,s in extra.items()]:
                    if name=='id':continue
                    try:obj[name]=(_extra_literal if name in extra else _literal)(row[j-1],i,name)
                    except ValueError:
                        # Keep an explicit gap. Do not execute formulas in unselected fields.
                        unsupported.append(name)
                observe(obj,by_number.get(i),unsupported)
            if i not in by_number:
                continue
            item = by_number[i]
            for k,j in cols.items():
                cell = row[j-1]
                actual = key if k=='id' else _literal(cell, i, k)
                ensure(k in item and actual == item[k],
                       f'Расхождение с исходником · строка {i}, поле {k}, столбец {j}')
            found.add(i)
            compared.append([i, key, digest({k:item[k] for k in cols})])
        ensure(len(found) == len(by_number), 'Не найдены строки '+str(sorted(set(by_number)-found)[:8]))
        return dict(sheet=meta['sheet'], sha256=meta['sha256'], source_rows=len(source_ids),
                    matched=len(found), outside=len(source_ids)-len(found), cells=len(found)*len(cols),
                    fields=sorted(cols), other_fields=sorted(set(DOCUMENT)-set(cols)),
                    record_hash=digest(compared), source_index=digest(source_ids))
    finally:
        book.close()


def _criteria(reg):
    batches = {}
    for c in reg['criteria']:
        batches.setdefault(c['source'], []).append(c)
    matched = []
    for file, values in batches.items():
        ensure(len({c['sha256'] for c in values}) == 1, 'Разные редакции критерия · '+file)
        raw = _file(file, values[0]['sha256'], {'.txt','.md'}, 4 * 1024**2).decode('utf-8-sig')
        spans = []
        for c in values:
            start = raw.find(c['text'])
            ensure(start >= 0 and raw.find(c['text'], start+1) == -1,
                   'Нужен один дословный фрагмент критерия · '+c['id'])
            spans.append((start, start+len(c['text']), c['id']))
        spans.sort()
        ensure(all(r[0] >= l[1] for l,r in zip(spans, spans[1:])), 'Критерии перекрываются · '+file)
        matched.append((file, values[0]['sha256'], spans))
    return dict(files=len(batches), matched=len(reg['criteria']), fragment_hash=digest(sorted(matched)))


def check(reg, layout):
    try:
        book = _book(reg, layout)
        criteria = _criteria(reg) if layout.get('criteria') == 'verbatim' else dict(matched=0)
    except (OSError, BadZipFile, KeyError, RuntimeError, UnicodeError) as exc:
        raise ValueError('Источник недоступен или повреждён · '+type(exc).__name__) from exc
    return dict(method='xlsx-literal/1', layout=layout, book=book, criteria=criteria,
                criteria_unchecked=len(reg['criteria'])-criteria['matched'],
                scope_reviewed=False, references_unchecked=len(reg['source'].get('references', {})),
                engineering_accepted=False)


def source_status(it):
    reg = it if it['kind']=='registry' else it.get('registry',{})
    locked = reg.get('source_receipt')
    if not locked:
        return dict(status='declared', matched=0, criteria_matched=0)
    extra={}
    if it.get('regime_log'):
        current=it['regime_log'][-1]
        extra=dict(operating_criterion=current['criterion']['id'],operating_matched=current['receipt']['matched'])
    return dict(status='compared_at_import', matched=locked['book']['matched'],**extra,
                criteria_matched=locked['criteria']['matched'], receipt=digest(locked),
                fields=locked['book']['fields'], outside=locked['book']['outside'])


def recheck(name, revision=None, layout=None):
    from .panel import state
    from .panel_project import registry
    _,tag,it,_,_ = state(name, revision)
    ensure(it['kind']!='module','Откройте сам реестр или сборку')
    reg = registry(it)
    saved = reg.get('source_receipt')
    if saved:
        ensure(not layout or layout == saved['layout'], 'Проверяйте по закреплённым столбцам')
        layout = saved['layout']
    ensure(layout, 'Нужны номера и заголовки исходных столбцов')
    result = check(reg, layout)
    ensure(not saved or result == saved, 'Источник и сохранённая проверка расходятся')
    from .panel_scope import references
    attached=references(reg)
    from .panel_regime import source_record
    rec=source_record(it)
    if rec:ensure(rec==it['regime_log'][-1]['receipt'],'Изменилось решение об области проверки')
    return dict(**tag,operating_source=rec, compared=True, pinned=bool(saved), receipt=digest(result), details=result,
                reference_checks=attached,attachments_match=all(x['verified'] for x in attached) if attached else None,
                transfer_verified=False)


def attest(name, parent, note, impact, layout):
    """Add source evidence to an embedded legacy project without rewriting P0."""
    from .panel_project import base, registry, write
    old, _, _ = base(name, parent, note, impact)
    ensure(old['kind']=='registry' or old.get('embedded'), 'Сначала закрепите проект в одном файле')
    item = deepcopy(old)
    reg = registry(item)
    saved = reg.get('source_receipt')
    if saved:
        ensure(all(layout.get('columns',{}).get(k)==j for k,j in saved['layout']['columns'].items())
               and (not saved['criteria']['matched'] or layout.get('criteria')=='verbatim'),
               'Нельзя ослаблять проверку исходников')
    result = check(reg, layout)
    ensure(saved != result, 'Источник уже сверен. Для повторной проверки используйте panel_source')
    reg['source_receipt'] = result
    return write(name, parent, item, note, source=source_status(item), details=result)
