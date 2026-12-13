import argparse
import asyncio
from datetime import UTC, date, datetime

from paisa_pilot.config import get_mode, get_settings
from paisa_pilot.guardrails.check import get_guard
from paisa_pilot.memory import NotSaved, confirm_fact
from paisa_pilot.storage.chat_usage import add_usage
from paisa_pilot.storage.facts import FactError, clear_facts, delete_fact, load_facts
from paisa_pilot.storage.install import install_id
from paisa_pilot.tracing import flush_tracer, get_tracer


def _db():
    from paisa_pilot.db import get_engine

    return get_engine().begin()


def _intent():
    """The second opinion, from the chat model; None when OpenAI is not set up."""
    settings = get_settings()
    if settings.openai_api_key is None or not settings.openai_model:
        return None
    from langchain_openai import ChatOpenAI

    from paisa_pilot.guardrails.intent import ModelIntentChecker

    return ModelIntentChecker(
        ChatOpenAI(model=settings.openai_model, api_key=settings.openai_api_key)
    )


def _record(used_in: int, used_out: int) -> None:
    """Count second-opinion tokens in a transaction of their own."""
    with _db() as conn:
        add_usage(conn, date.today(), used_in, used_out)


def save(fact: str, subject: str, replaces: int | None = None) -> int:
    """Save a fact after the same checks as the dashboard; prints the outcome."""
    guard, mode = get_guard(), get_mode()
    with _db() as conn:
        me = install_id(conn)
        try:
            asyncio.run(
                confirm_fact(
                    conn,
                    me,
                    fact,
                    subject,
                    replaces,
                    datetime.now(UTC),
                    guard=guard,
                    intent=_intent() if guard is not None else None,
                    tracer=get_tracer(),
                    trace_user="demo" if mode == "demo" else me,
                    tags=[mode, "memory"],
                    record_usage=_record,
                )
            )
        except (FactError, NotSaved) as error:
            print(error)
            return 1
        finally:
            flush_tracer()
    print("Saved.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="memory", description="Remembered facts.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show every remembered fact")
    add = commands.add_parser("add", help="remember a fact")
    add.add_argument("fact")
    add.add_argument("--subject", required=True, help="one word or short name it is about")
    add.add_argument("--replaces", type=int, help="the id of a fact this replaces")
    delete = commands.add_parser("delete", help="forget one fact")
    delete.add_argument("id", type=int)
    commands.add_parser("clear", help="forget every fact")
    args = parser.parse_args(argv)
    now = datetime.now(UTC)

    with _db() as conn:
        me = install_id(conn)
        if args.command == "list":
            facts, _ = load_facts(conn, me, now)
            for f in facts:
                print(f"[{f.id}] {f.subject}: {f.text} (last used {f.last_used_at.date()})")
            if not facts:
                print("No facts remembered.")
            return 0
        if args.command == "delete":
            if delete_fact(conn, me, args.id):
                print("Forgotten.")
                return 0
            print("No fact with that id.")
            return 1
        if args.command == "clear":
            print(f"Forgot {clear_facts(conn, me)} facts.")
            return 0
    return save(args.fact, args.subject, args.replaces)


if __name__ == "__main__":
    raise SystemExit(main())
