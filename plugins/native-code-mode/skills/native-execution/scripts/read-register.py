"""Проверка ведомости и связанного правила. Одна CSV-запись на строку, UTF-8 с BOM или без.
Запуск: table.csv rules.md KEY RULE_MARKER COMMAND_MARKER COUNT PAGE_SIZE.
Числа и строки проверяются до выдачи результата. Для сверки страниц нужен независимый эталон.
"""
import csv
import hashlib
import json
from pathlib import Path
import sys


def read_register(table, rules, key, marker, command, count, page_size):
    if not key or not marker or not command or count < 1 or page_size < 1:
        raise ValueError('Нужны ключ, признаки правила, число строк и размер страницы')
    parts, keys = [], set()
    found = None

    def receipt(lines):
        # Canonical bytes of line-oriented pages, matching Windows WriteLine.
        # Never confuse this hash with the checksum of the original file.
        h, size = hashlib.sha256(), 0
        for line in lines:
            data = (line + '\r\n').encode('utf-8')
            h.update(data)
            size += len(data)
        return {'bytes': size, 'sha256': h.hexdigest()}

    with Path(table).open(encoding='utf-8-sig', newline='') as source:
        header = next(csv.reader([source.readline()], delimiter=';', strict=True))
        if not all(name.strip() for name in header) or len(set(header)) != len(header) or not {'Ключ', 'Позиции', 'Кол-во'} <= set(header):
            raise ValueError('Неверные заголовки ведомости')
        chunk = []
        for n, line in enumerate(source, 1):
            text = line.rstrip('\r\n')
            row = next(csv.reader([text], delimiter=';', strict=True))
            if len(row) != len(header):
                raise ValueError(f'Нарушена структура строки {n}')
            item = dict(zip(header, row))
            name = item['Ключ']
            if not name.strip() or name in keys:
                raise ValueError(f'Пустой или повторный ключ в строке {n}')
            keys.add(name)
            if name == key:
                found = {'index': n, 'page': (n - 1) // page_size + 1, 'key': name,
                         'qty': item['Кол-во'], 'position': item['Позиции']}
            chunk.append(text)
            if len(chunk) == page_size:
                parts.append(receipt(chunk))
                chunk = []
        if chunk:
            parts.append(receipt(chunk))
    if len(keys) != count or found is None:
        raise ValueError('Ведомость неполная или нужная запись отсутствует')

    selection = []
    def rule_lines():
        with Path(rules).open(encoding='utf-8-sig', newline='') as aux:
            for line in aux:
                text = line.rstrip('\r\n')
                if marker in text and command in text:
                    if selection:
                        raise ValueError('Найдено несколько правил')
                    selection.append(text)
                yield text

    parts.append(receipt(rule_lines()))
    if len(selection) != 1:
        raise ValueError('Нужное правило отсутствует')
    return {**found, 'count': len(keys), 'unique': len(keys), 'rule': selection[0], 'parts': parts}


if __name__ == '__main__':
    table, rules, key, marker, command, count, page_size = sys.argv[1:]
    print(json.dumps(read_register(table, rules, key, marker, command, int(count), int(page_size)),
                     ensure_ascii=False, separators=(',', ':')))
