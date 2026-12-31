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
    cli.add_argument('record',nargs='?')
    cli.add_argument('--summary',action='store_true',help='Показать изменения от первой открытой правки')
    cli.add_argument('--view',choices=['history','owner','sources','fields','paths','requests'],default='owner')
    cli.add_argument('--base-revision',type=int)
    cli.add_argument('--ref')
    cli.add_argument('--node')
    cli.add_argument('--offset',type=int,default=0)
    cli.add_argument('--build',type=int)
    cli.add_argument('--sha256')
    cli.add_argument('--outcome',choices=['observed','disproved','inconclusive'])
    cli.add_argument('--field',help='Полный ключ характеристики в карточке')
    cli.add_argument('--locator',help='Страница и строка таблицы в источнике')
    cli.add_argument('--action', choices=['accept','reject','confirm','witness','card'])
    cli.add_argument('--revision', type=int)
    cli.add_argument('--owner')
    cli.add_argument('--evidence')
    cli.add_argument('--note')
    args = cli.parse_args()
    if args.summary:
        from engine.panel_delta import backlog
        from engine.storage import snapshot
        ensure(not args.action and args.offset>=0,'Сводка доступна только для чтения. Проверьте смещение.')
        with snapshot(args.name):
            report=backlog(args.name,revision=args.revision,base_revision=args.base_revision,view=args.view,
                           ref=args.ref,node=args.node,offset=args.offset,limit=100)
        print(json.dumps(report,ensure_ascii=False,indent=2))
        return
    _, tag, item, _, impact = state(args.name)
    if args.action=='card':
        from engine.panel_ratings import review,properties
        ensure(args.record and args.field and args.locator and args.evidence and args.sha256 and args.revision==tag['revision'],
               'Укажите карточку, поле, страницу, файл, SHA-256 и редакцию.')
        ensure(sys.stdin.isatty() and sys.stdout.isatty(),'Нужна интерактивная консоль владельца')
        card=[c for m in item.get('modules',()) for c in m.get('resources',()) if c['id']==args.record]
        ensure(len(card)==1,'Неизвестная карточка')
        fields=[v for k,v,_,_ in properties(card[0]) if k==args.field]
        ensure(len(fields)==1,'Неизвестное поле')
        print(json.dumps(dict(article=card[0].get('article'),field=args.field,value=fields[0],outcome=args.outcome,
                              file=args.evidence,locator=args.locator),ensure_ascii=True))
        ensure(input('Введите ключ поля повторно: ')==args.field,'Ввод отменён')
        print(json.dumps(review(args.name,args.revision,impact,args.record,args.field,args.outcome,
                                args.owner,args.locator,args.evidence,args.sha256,args.note),ensure_ascii=False))
        return
    if args.action=='witness':
        from engine.panel_qualification import measurement
        ensure(args.record and args.build and args.sha256 and args.evidence and args.revision==tag['revision'],
               'Укажите сигнал, редакцию, сборку, файл протокола и SHA-256')
        ensure(sys.stdin.isatty() and sys.stdout.isatty(), 'Нужна интерактивная консоль владельца')
        label=f'{args.name} · {args.build} · {args.record} · {args.outcome} · {args.evidence}'
        print(label)
        ensure(input('Введите обозначение испытанного выхода повторно: ')==args.record,'Ввод отменён')
        print(json.dumps(measurement(args.name,args.revision,impact,args.record,args.build,args.outcome,
                                    args.owner,args.evidence,args.sha256,args.note),ensure_ascii=False))
        return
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
