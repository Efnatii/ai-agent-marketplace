"""Идентификатор restic или последний срез к заданному моменту времени."""
from datetime import UTC, datetime
import re


DIGEST = re.compile('[a-f0-9]{8,64}')
STAMP = re.compile(r'(\d{4}-\d\d-\d\d)(?:T(\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(Z|[+-]\d\d:\d\d))?', re.ASCII)


def moment(value):
    match = STAMP.fullmatch(value)
    if not match:
        raise ValueError('Укажите дату ГГГГ-ММ-ДД или полное время с Z либо смещением')
    date, clock, fraction, zone = match.groups()
    if not clock:
        clock, fraction, zone = '23:59:59', '999999999', 'Z'
    if zone != 'Z' and (int(zone[1:3]) > 23 or int(zone[4:]) > 59):
        raise ValueError('Неверное смещение времени')
    ts = datetime.fromisoformat(date + 'T' + clock + zone).astimezone(UTC)
    return ts, int((fraction or '').ljust(9, '0'))


def when(row):
    return moment(row['time'])


def choose(rows, key):
    if DIGEST.fullmatch(key):
        options = [row for row in rows if row['id'].startswith(key)]
        if len(options) != 1:
            raise ValueError('Требуется один срез с указанным идентификатором')
        return options[0]
    limit = None if key == 'latest' else moment(key)
    options = [row for row in rows if limit is None or when(row) <= limit]
    if not options:
        raise ValueError('К этому моменту нет подходящих срезов')
    return max(options, key=lambda row: (when(row), row['id']))
