"""Адреса частей и зависимости из штатных парсеров. Пользовательский код не запускается."""
from collections import Counter
from contextlib import closing
import os
import posixpath
import shutil
import sys
import zlib
import ast
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import zipfile
from xml.etree import ElementTree as XML

LIMIT = 4 * 1024 * 1024
TEXT = frozenset('md markdown txt rst adoc py pyi js ts tsx jsx mjs vue css html htm xml svg ini json toml yaml yml csv tsv sql ps1 h c cpp hpp rs'.split())
OOXML = frozenset('docx pptx xlsx'.split())


def xml(raw):
    if len(raw) > LIMIT or b'\0' in raw or re.search(rb'<!\s*(?:DOCTYPE|ENTITY)', raw, re.I):
        raise ValueError('Небезопасная или слишком большая XML-часть')
    return XML.fromstring(raw)


def text(raw):
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return raw.decode('utf-16')
    if b'\0' in raw:
        raise ValueError('Бинарное содержимое')
    return raw.decode('utf-8-sig')


def package(p, ext, limit, parts, refs):
    excerpts = []
    with zipfile.ZipFile(p) as z:
        files = z.infolist()
        if len(files) > 8192 or sum(e.file_size for e in files) > limit:
            raise ValueError('Пакет за пределами политики')
        if len({e.filename for e in files}) != len(files):
            raise ValueError('Повтор имени внутри пакета')
        room = 256 * 1024
        for entry in files:
            name = entry.filename
            if entry.is_dir():
                continue
            if (entry.flag_bits & 1 or name != entry.orig_filename or
                    re.search(r'(^[\\/]|(^|[\\/])\.\.([\\/]|$)|:)', name)):
                raise ValueError('Недопустимый или закрытый элемент')
            items = dict(at=name, size=entry.file_size, crc=f'{entry.CRC:08x}', role='часть пакета')
            parts.append(items)
            if entry.file_size > LIMIT:
                continue
            if ext in OOXML and name.endswith('.rels'):
                for elem in xml(z.read(entry)):
                    target = elem.get('Target', '')
                    if target and elem.get('TargetMode') == 'External':
                        refs.append(dict(at=name + '#' + elem.get('Id', ''), kind='внешний ресурс', target=target))
            elif ext in OOXML and re.fullmatch(r'word/document.xml|xl/workbook.xml|ppt/slides/slide\d+\.xml', name):
                root = xml(z.read(entry))
                for elem in root.iter():
                    tag = elem.tag.rsplit('}', 1)[-1]
                    if tag in ('sheet', 'bookmarkStart', 'cNvPr', 'docPr', 'alias', 'tag', 'definedName'):
                        label = next((v for k, v in elem.items() if k.rsplit('}', 1)[-1] in ('name', 'val')), '')
                        if label and len(parts) < 10000:
                            parts.append(dict(at=name + '#' + label[:180], role=tag))
            elif ext not in OOXML and room and Path(name).suffix[1:].lower() in TEXT:
                try:
                    part = text(z.read(entry))
                    excerpts.append('## ' + name + '\n\n' + part[:room])
                    room -= min(room, len(part))
                except (UnicodeError, ValueError):
                    continue
    return '\n\n'.join(excerpts)


def inspect_file(p, ext, *, unpack=128 * 1024 * 1024, content=False):
    out = dict(format=ext, parts=[], refs=[], status='opaque')
    parts, refs = out['parts'], out['refs']
    try:
        if ext in OOXML or zipfile.is_zipfile(p):
            body = package(p, ext, unpack, parts, refs)
            if content and ext not in OOXML:
                out['body'] = '## Опись ZIP\n\n' + '\n'.join(
                    f"- {a['at']} · {a['size']} байт" for a in parts) + '\n\n' + body
            out['status'] = 'package'
        elif ext in ('db', 'sqlite', 'sqlite3'):
            with p.open('rb') as f:
                if f.read(16) != b'SQLite format 3\0':
                    return out
            con = sqlite3.connect(p.resolve().as_uri() + '?immutable=1&mode=ro', uri=True)
            try:
                con.execute('pragma trusted_schema=off')
                con.execute('pragma query_only=on')
                con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, LIMIT)
                for kind, name, table in con.execute('select type,name,tbl_name from sqlite_schema limit 1000'):
                    parts.append(dict(at=name, role=kind, owner=table))
                if content and parts:
                    out['body'] = '## Схема SQLite\n\n' + '\n'.join(
                        f"- {v['role']} · {v['at']} · {v['owner']}" for v in parts)
                out['status'] = 'schema'
            finally:
                con.close()
        elif ext in TEXT and p.stat().st_size <= LIMIT:
            raw = p.read_bytes()
            data = text(raw)
            if ext in ('py', 'pyi') and len(raw) < 768 * 1024:
                for node in ast.walk(ast.parse(data)):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        parts.append(dict(at=f'{node.lineno}–{node.end_lineno}', role=type(node).__name__, name=node.name))
                    if isinstance(node, (ast.ImportFrom, ast.Import)):
                        if isinstance(node, ast.ImportFrom) and node.module:
                            names = [node.module]
                        else:
                            names = [a.name for a in node.names]
                        for name in names:
                            dots = getattr(node, 'level', 0)
                            refs.append(dict(at=str(node.lineno), kind='импорт',
                                             target='../' * max(0, dots - 1) + name.replace('.', '/') + '.py'))
            elif ext in ('svg', 'xml'):
                root = xml(raw)
                parts.append(dict(at='/', role=root.tag.rsplit('}', 1)[-1], **{
                    k: root.get(k) for k in ['viewBox', 'width', 'height'] if root.get(k)}))
                for num, elem in enumerate(root.iter(), 1):
                    key = elem.get('id', '')
                    addr = '#' + key if key else str(num)
                    if key and len(parts) < 3000:
                        parts.append(dict(at=addr, role=elem.tag.rsplit('}', 1)[-1], **{
                            k: elem.get(k)[:100] for k in ['fill', 'stroke', 'transform'] if elem.get(k)}))
                    for arg, v in elem.items():
                        if arg.rsplit('}', 1)[-1] in ('href', 'src') and not v.startswith(('data:', '#')):
                            refs.append(dict(at=addr, kind='ссылка', target=v[:1024]))
            elif ext in ('csv', 'tsv'):
                row = next(csv.reader(io.StringIO(data), delimiter=delimiter(data, ext)), [])
                parts.extend(dict(at=str(i), role='поле', name=name[:160]) for i, name in enumerate(row[:256], 1))
            elif ext == 'json':
                root = json.loads(data)
                if isinstance(root, dict):
                    parts.extend(dict(at='/' + str(k)[:160], role=type(v).__name__) for k, v in list(root.items())[:512])
                elif isinstance(root, list):
                    parts.append(dict(at='/', role='массив', size=len(root)))
            for n, line in enumerate(data.splitlines(), 1):
                if len(refs) >= 2000:
                    break
                if ext in ('md', 'markdown', 'adoc') and line.startswith('#') and len(parts) < 2048:
                    parts.append(dict(at=str(n), role='раздел', name=line.strip('# ')[:180]))
                for match in re.finditer(
                    r'(?:\[\[|\]\(|\b(?:href|src)\s*=\s*["\x27]|#include\s*["<]|'
                    r'\b(?:from|import|require\()\s*["\x27]|url\(["\x27]?)'
                    r'([^"\x27<>\[\]\)|\r\n]{1,512})', line[:8192]):
                    target = match[1].strip()
                    if target and not target.startswith(('#', 'data:')):
                        refs.append(dict(at=str(n), kind='ссылка', target=target))
            out['status'] = 'text'
        elif ext in TEXT:
            out['status'] = 'limit'
    except (ValueError, OSError, OverflowError, RecursionError, SyntaxError, XML.ParseError,
            EOFError, NotImplementedError, RuntimeError, zipfile.BadZipFile, sqlite3.Error, csv.Error) as exc:
        out = dict(format=ext, status='review', reason=type(exc).__name__, refs=[], parts=[])
    if len(out['refs']) > 2000 or len(out['parts']) > 10000:
        out.update(refs=out['refs'][:2000], parts=out['parts'][:10000], limited=True)
    return out


def delimiter(data, ext):
    if ext == 'tsv':
        return '\t'
    try:
        return csv.Sniffer().sniff(data[:8192], delimiters=';,\t|').delimiter
    except csv.Error:
        first = data.splitlines()[0] if data else ''
        return max(';,\t|', key=first.count)


def checksum(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def normalized(s):
    return re.sub(r'[\W_]+', ' ', s.casefold().replace('ё', 'е')).strip()


def clean(s):
    return re.sub(r'[\r\n\x00-\x1f]+', ' ', str(s)).translate(str.maketrans({
        '[': '［', ']': '］', '|': '¦', '<': '‹', '>': '›', chr(96): 'ʼ'}))[:340]


def spreadsheets(p, maxcols):
    def value(node):
        return ''.join(t.text or '' for t in node.iter() if t.tag.rsplit('}', 1)[-1] == 't')
    with zipfile.ZipFile(p) as z:
        shared = []
        if 'xl/sharedStrings.xml' in z.namelist():
            shared = [value(item) for item in xml(z.read('xl/sharedStrings.xml'))]
        targets = {e.get('Id'): e.get('Target') for e in xml(z.read('xl/_rels/workbook.xml.rels'))
                   if e.get('TargetMode') != 'External' and e.get('Type', '').endswith('/worksheet')}
        for sheet in xml(z.read('xl/workbook.xml')).iter():
            if sheet.tag.rsplit('}', 1)[-1] != 'sheet':
                continue
            code = next((v for k, v in sheet.items() if k.endswith('}id')), None)
            if code not in targets or sheet.get('state', 'visible') != 'visible':
                continue
            target = posixpath.normpath(posixpath.join('xl', targets[code])).lstrip('/')
            if not re.fullmatch('xl/worksheets/[a-zA-Z0-9_-]+[.]xml', target):
                raise ValueError('Имя листа')
            label = sheet.attrib['name']
            for row in xml(z.read(target)).iter():
                if row.tag.rsplit('}', 1)[-1] != 'row':
                    continue
                if row.get('hidden') in ('true', '1'):
                    raise ValueError('Скрытые позиции')
                fields = {}
                for cell in row:
                    if cell.tag.rsplit('}', 1)[-1] != 'c':
                        continue
                    col = 0
                    for char in re.match('^[A-Z]{1,3}', cell.attrib['r'])[0]:
                        col = 26 * col + ord(char) - 64
                    if col > maxcols:
                        raise ValueError('Слишком много колонок')
                    kind = cell.get('t')
                    raw = next((n.text for n in cell if n.tag.endswith('}v')), None)
                    if any(n.tag.endswith('}f') for n in cell):
                        raw = '⟦формула, проверьте в книге⟧'
                    elif kind == 's' and raw is not None and raw.isdigit():
                        raw = shared[int(raw)]
                    elif kind == 'inlineStr':
                        raw = value(cell)
                    fields[col] = raw
                yield label, int(row.get('r', '0')), [fields.get(i) for i in range(1, max(fields, default=0) + 1)]


def bind(rows, cfg):
    vocab = {k: [normalized(a) for a in aliases] for k, aliases in cfg['columns'].items()}
    headings, result, notes = {}, [], []
    for sheet, line, values in rows:
        if len(values) > cfg['maxColumns'] or len(result) >= cfg['maxRows']:
            raise ValueError('Предел строк или полей')
        if not any(values):
            continue
        if sheet not in headings:
            clean_names = [normalized(str(v or '')) for v in values]
            mapping = {}
            for k, keys in vocab.items():
                choice = next((a for a in keys if a in clean_names), None)
                if choice and clean_names.count(choice) == 1:
                    mapping[k] = clean_names.index(choice)
            if 'key' in mapping and len(mapping) > 1:
                headings[sheet] = (values, mapping)
            continue
        headers, mapping = headings[sheet]
        cols = {k: values[i].strip() if i < len(values) and values[i] and values[i].strip() else None
                for k, i in mapping.items()}
        if not cols['key'] or cols['key'].startswith('⟦'):
            notes.append([sheet, line, 'Нет однозначного кода'])
            continue
        identity = [sheet, cols['key'], cols.get('supplier'), cols.get('warehouse')]
        result.append((json.dumps(identity, ensure_ascii=False), sheet, line, cols['key'],
                       json.dumps(cols, ensure_ascii=False), json.dumps(values, ensure_ascii=False)))
    counts = Counter(row[0] for row in result)
    return ([(*row, int(counts[row[0]] > 1)) for row in result],
            {s: {k: [i + 1, h[i]] for k, i in m.items()} for s, (h, m) in headings.items()}, notes)


def instructions(info, ext, details, table, cfg):
    lines = ['## Как работать с копией', '', '1. Зафиксируйте номер версии и откройте копию. Сверьте формат, связанные файлы и доступные инструменты.']
    advice = {
        'docx': ('В Word найдите закладки, теги полей, разделы и колонтитулы по описи. Заменяйте содержимое полей с сохранением стилей абзацев и границ ячеек.',
                 'Обновите оглавление и поля в копии. Сопоставьте разрывы страниц, нумерацию, колонтитулы и общий вид с оригиналом.'),
        'xlsx': ('В Excel сверьте имена листов, адреса, единицы, разделитель и типы данных. Сохраните начальные нули в артикулах. Заполняйте только подтверждённые входные ячейки.',
                 'Выполните пересчёт в исходном редакторе. Проверьте формулы, диапазоны, итоги, единицы и печать. Пустое значение означает отсутствие данных.'),
        'pptx': ('В PowerPoint найдите слайд и объект по имени. Перед переносом проверьте тему, образец, макет и порядок слоёв.',
                 'Сверьте шрифты, группировку, кадрирование, заметки и порядок анимаций в режиме показа.'),
        'svg': ('В векторном редакторе откройте группу по id. Сверьте viewBox, матрицы вложенных трансформаций, цвета и ссылки на defs.',
                'При переносе переименуйте конфликтующие id вместе с их ссылками. Сравните геометрию и прозрачность на двух фонах.'),
        'pdf': ('Найдите нужную страницу и область. Сверьте текстовый слой с изображением. Изменения вносите в редактируемую копию первоисточника.',
                'Снова экспортируйте PDF. Сопоставьте размеры страниц и номера, шрифты, области и таблицы. Скан требует проверки OCR.'),
        'image': ('Проверьте пиксельные размеры, поля, ориентацию, прозрачность и цветовой профиль. Сохраните оригинальное соотношение сторон.',
                  'Проверьте изображение в масштабе 1 к 1 и в целевом размере. Сверьте прозрачные края и выравнивание на фоне проекта.'),
        'code': ('Сверьте импорты и точки входа. Меняйте исходник на отдельной ветке, сохраните внешние имена и контракты функций.',
                 'Проверьте разницу с исходной версией Git, совместимость вызовов и профильные тесты в доверенной среде.'),
        'table': ('Проверьте заголовки, кодировку, разделители и ключ строки. Сохраняйте идентификаторы текстом вместе с начальными нулями.',
                  'Сверьте повторы, единицы, пустые значения, нули и итог по каждой группе. Сохраните кодировку и порядок колонок.'),
        'package': ('Работайте с копией пакета. Сверьте пути вложений, форматы и связанные файлы. Не выполняйте вложенные сценарии.',
                    'После сборки сравните имена и контрольные суммы частей. Повторно откройте копию в профильном редакторе.'),
        'schema': ('Откройте согласованную копию SQLite только для чтения. Сопоставьте таблицы, индексы и ключи со схемой приложения.',
                   'Проверьте согласованность связей и целостность через SQLite перед переносом в другой проект.')
    }
    key = ('table' if ext in ('csv', 'tsv') else 'image' if info['route'] == 'image'
           else 'code' if info.get('code') else ext if ext in advice else details['status'])
    edit, verify = advice.get(key, ('Разметьте заменяемые фрагменты и связанные с ними разделы в копии.',
                                    'Сравните разницу по разделам и повторно откройте результат в исходном приложении.'))
    lines += ['2. ' + edit, '3. ' + verify,
              '4. Для переноса сохраните копию в целевом наборе вместе со ссылкой на эту редакцию и указанием изменённых частей. Исходные ограничения продолжают действовать.',
              '', '## Адреса и зависимости', '']
    if not details['parts']:
        lines.append('Точные адреса не получены. Нужна проверка в редакторе.')
    for point in details['parts'][:cfg['maxPartLines']]:
        lines.append('- ' + clean(point['at']) + ' · ' + clean(point['role']) + ' · ' +
                     ' · '.join(clean(k) + ' ' + clean(v) for k, v in point.items() if k not in ('at', 'role')))
    if len(details['parts']) > cfg['maxPartLines'] or details.get('limited'):
        lines.append('Показана часть описи. Полный состав сверяйте по оригиналу.')
    for point in details['refs'][:cfg['maxPartLines']]:
        lines.append('- ' + clean(point['at']) + ' · ' + clean(point['kind']) + ' → ' + clean(point['target']))
    if table:
        lines += ['', '## Ключи и поля', '']
        for sheet, fields in table.items():
            lines.append('- ' + clean(sheet) + ' · ' + ' · '.join(
                clean(col) + ' ' + clean(label) + ' (' + clean(k) + ')' for k, (col, label) in fields.items()))
    if details.get('warning'):
        lines += ['', 'Нужно проверить обработку · ' + clean(details['warning'])]
    return '\n'.join(lines) + '\n'


def collect(receipt):
    folder = Path.cwd()
    state = Path(os.environ['ATLAS_WORK']).resolve()
    store = Path(os.environ['ATLAS_DESTINATION']).resolve()
    if folder.resolve() != state / 'work' / str(receipt):
        raise ValueError('Неверный каталог разбора')
    cfg = json.loads(Path(__file__).with_name('fields.json').read_text('utf-8-sig'))
    with closing(sqlite3.connect(state / 'ledger.db', timeout=20)) as db:
        db.row_factory = sqlite3.Row
        info = dict(db.execute('SELECT * FROM receipts WHERE id=?', (receipt,)).fetchone())
        policy = json.loads(db.execute('SELECT policy FROM options').fetchone()[0])
        route, ext = info['route'], info['ext']
        if route not in ('office', 'pdf', 'text', 'image', 'other', 'encoding'):
            return
        src = folder / ('source.' + ext)
        if route == 'other':
            src = store / 'Файлы/Версии' / info['file']
        if src.resolve() != src or checksum(src) != info['sha256']:
            raise ValueError('Файл изменился во время проверки')
        original = src
        info['code'] = ext in policy.get('versions', {}).get('git', [])
        try:
            details = inspect_file(src, ext, unpack=policy['maxUnpackedBytes'], content=route == 'other')
        except (zlib.error, KeyError, TypeError) as exc:
            details = dict(status='review', refs=[], parts=[], reason=type(exc).__name__)
        generated = details.pop('body', '')
        output = folder / 'body.md'
        records, mapping, skipped = [], {}, []
        if generated and ext not in OOXML and not info['code']:
            shutil.copyfile(src, folder / ('source.' + ext))
            output.write_text(generated, 'utf-8')
            route = 'text'
        elif route in ('text', 'encoding'):
            raw = src.read_bytes()
            try:
                try:
                    value = text(raw)
                except UnicodeDecodeError:
                    if ext not in ('csv', 'tsv', 'txt') or not cfg.get('csvFallback'):
                        raise
                    value = raw.decode(cfg['csvFallback'])
                    details['warning'] = 'Проверить кодировку ' + cfg['csvFallback']
                if '\0' in value:
                    raise ValueError('Нулевой байт')
                if raw != value.encode('utf-8'):
                    output.write_bytes(value.encode('utf-8'))
                route = 'text'
            except (UnicodeError, ValueError):
                route = 'encoding'
                output.write_bytes(b'')
        if ext in ('csv', 'tsv') and route == 'text' or ext == 'xlsx' and route == 'office':
            try:
                if ext == 'xlsx':
                    rows = spreadsheets(src, cfg['maxColumns'])
                else:
                    data = output.read_text('utf-8-sig')
                    reader = csv.reader(io.StringIO(data), delimiter=delimiter(data, ext), strict=True)
                    rows = (('Лист', reader.line_num, row) for row in reader)
                records, mapping, skipped = bind(rows, cfg)
            except (ValueError, KeyError, IndexError, TypeError, OverflowError, XML.ParseError,
                    csv.Error, zipfile.BadZipFile, zlib.error) as exc:
                details['warning'] = 'Ключи строк не извлечены · ' + type(exc).__name__
        details.update(mapping=mapping, missingKeys=len(skipped), duplicates=sum(v[-1] for v in records),
                       rowCount=len(records), visible=cfg['maxVisibleChanges'])
        (folder / 'handling.md').write_text(instructions(info, ext, details, mapping, cfg), 'utf-8')
        if checksum(original) != info['sha256']:
            raise ValueError('Файл изменился при разборе')
        with db:
            db.execute('UPDATE receipts SET route=?,detected=json_set(detected,\'$.structure\',?,\'$.rows\',?) WHERE id=?',
                       (route, details['status'], len(records), receipt))
            db.execute('INSERT OR REPLACE INTO part_maps VALUES(?,?)', (receipt, json.dumps(details, ensure_ascii=False)))
            db.execute('DELETE FROM table_values WHERE receipt=?', (receipt,))
            db.executemany('INSERT INTO table_values VALUES(?,?,?,?,?,?,?,?)',
                           ((receipt, *row) for row in records))


if __name__ == '__main__':
    collect(int(sys.argv[1]))
