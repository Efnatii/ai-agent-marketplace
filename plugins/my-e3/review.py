"""Local owner review. No MCP operation accepts, approves or signs anything."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True


def main():
    from engine.panel_project import owner_review
    from engine.panel import state
    from engine.common import ensure
    cli = argparse.ArgumentParser(description='Решение владельца по одному предложению или одной области влияния.')
    cli.add_argument('name')
    cli.add_argument('record')
    cli.add_argument('--action', choices=['accept','reject','confirm'])
    cli.add_argument('--revision', type=int)
    cli.add_argument('--owner')
    cli.add_argument('--evidence')
    cli.add_argument('--note')
    args = cli.parse_args()
    _, tag, item, _, impact = state(args.name)
    rows = [d for d in item.get('decisions', [])+item.get('reviews', []) if d['id']==args.record]
    ensure(len(rows)==1 and rows[0]['state']=='pending', 'Нет такого запроса в текущей редакции')
    print(json.dumps(dict(**tag,request=rows[0]),ensure_ascii=False,indent=2))
    if args.action is None:
        return
    ensure(sys.stdin.isatty() and sys.stdout.isatty(), 'Нужна интерактивная консоль владельца')
    ensure(args.revision==tag['revision'], 'Укажите текущую редакцию --revision')
    ensure(input('Для записи решения введите ID запроса из карточки выше: ')==args.record, 'Ввод отменён')
    out = owner_review(args.name, tag['revision'], impact, args.record,
                       args.action, args.note, args.owner, args.evidence)
    print(json.dumps(out,ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError,RuntimeError,OSError) as exc:
        sys.exit(str(exc))
