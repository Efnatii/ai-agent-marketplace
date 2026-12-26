"""Один исходник для нескольких заказов. Нужен собственный профиль install.py agent."""
import asyncio
import json
import sys
from uuid import uuid4
from native_client import connect, finish, launch, checked

FORMULA = 'print(sum(native_values["цены"]) * native_values["тираж"])'


def number(response):
    data = response.structuredContent
    if not data or data.get("state") != "completed" or data.get("exit_code") != 0:
        raise ValueError("Расчёт не завершён успешно")
    return int(data["stdout"]["text"].strip())


async def run_again(client, ref, prices, quantity, session):
    """Повтор запускает исходник целиком. Автоматического повторения после сбоя нет."""
    request = {
        "title": f"Рассчитать заказ на {quantity} экземпляров",
        "edit": {"action": "rerun", "ref": ref},
        "inputs": {"цены": prices, "тираж": quantity},
        "session_id": session, "output_format": "raw",
    }
    response = await client.call_tool("js", request)
    return number(await finish(client, response))


async def main(profile):
    name = "заказ-" + uuid4().hex[:10]
    async with connect(profile) as client:
        first = await launch(client, "Рассчитать первый заказ", FORMULA, "python",
                             inputs={"цены": [10, 20, 30], "тираж": 3}, code_ref=name)
        initial = number(await finish(client, first))
        match = checked(await client.call_tool("js", {
            "title": "Найти сохранённую формулу",
            "edit": {"action": "history", "query": name + " тираж", "limit": 2},
            "output_format": "raw",
        }))
        entries = match.structuredContent["items"]
        if len(entries) != 1 or entries[0]["ref"] != name or entries[0]["version"] != 1:
            raise ValueError("Исходник не идентифицирован однозначно")
        ref = entries[0]["ref"]
        results = await asyncio.gather(run_again(client, ref, [10, 20, 30], 4, "north"),
                                       run_again(client, ref, [8, 13, 21], 2, "south"),
                                       return_exceptions=True)
        failures = [e for e in results if isinstance(e, BaseException)]
        if failures:
            raise BaseExceptionGroup("Часть расчётов не удалась", failures)
        return {"initial": initial, "repeat": results, "version": entries[0]["version"]}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python examples/reuse.py PROFILE")
    print(json.dumps(asyncio.run(main(sys.argv[1])), ensure_ascii=False))
