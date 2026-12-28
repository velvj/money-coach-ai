"""Commands for the person who runs the app (ARCHITECTURE 4). In Docker:

    docker compose exec api python -m app.cli create-admin --email you@example.com
    docker compose exec api python -m app.cli seed

`create-admin` is the only way to get an admin (PRD BR-A9): there is no admin sign-up. Passwords are asked
for, never given as an option, because options stay in the terminal's history and in the process list. A
script or a cloud job can send the password on standard input.
"""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Coroutine

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.core.db import get_engine, get_sessionmaker
from app.core.errors import ProblemError
from app.modules.auth import service
from app.modules.auth.schemas import SignupIn
from app.modules.seed.templates import SEED_TEMPLATES, seed_templates
from app.modules.seed.users import SEED_USERS, missing_users, onboard_seed_user, seed_users


class CommandError(Exception):
    """A message for the person at the terminal; no stack trace."""


def read_password() -> str:
    if not sys.stdin.isatty():
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass.getpass("Password (at least 10 characters): ")
    if getpass.getpass("The same password again: ") != password:
        raise CommandError("The two passwords are different.")
    return password


def check_account(email: str, password: str) -> SignupIn:
    """The same fields as sign-up; common passwords are refused where the account is written (PRD BR-A1).
    The message never repeats what was typed."""
    try:
        return SignupIn(email=email, password=password)
    except ValidationError as exc:
        raise CommandError("\n".join(f"{e['loc'][0]}: {e['msg']}" for e in exc.errors())) from None


async def create_admin(email: str) -> None:
    account = check_account(email, read_password())
    user_id = await service.create_admin(get_sessionmaker(), email=account.email, password=account.password)
    print(f"created admin {account.email} ({user_id})")


async def seed() -> None:
    """Safe to run again: what exists is left as it is, passwords and edited templates included."""
    maker = get_sessionmaker()
    missing = await missing_users(maker, SEED_USERS)
    if missing:
        print("One password for these accounts:", ", ".join(user.email for user in missing))
        password = read_password()
        for user in missing:
            check_account(user.email, password)
        await seed_users(maker, missing, password)
    for user in SEED_USERS:
        print("created" if user in missing else "already there", user.role, user.email)
    added = await seed_templates(maker, SEED_USERS[0].id, SEED_TEMPLATES)
    for template in SEED_TEMPLATES:
        print("created" if template in added else "already there", "template", template.name)
    for user in SEED_USERS:
        if await onboard_seed_user(maker, user):
            print("set up", user.email, "with a template")


async def _run(command: Coroutine[None, None, None]) -> None:
    try:
        await command
    finally:
        await get_engine().dispose()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Money Coach commands")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="create an admin account (PRD BR-A9)")
    admin.add_argument("--email", required=True)
    commands.add_parser("seed", help="create the admin, the test users and the default templates (PRD F17)")
    args = parser.parse_args(argv)

    # psycopg can't use Windows' default event loop (see tests/conftest.py)
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    command = create_admin(args.email) if args.command == "create-admin" else seed()
    try:
        asyncio.run(_run(command), loop_factory=loop_factory)
    except (CommandError, ProblemError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        # `hide_parameters` keeps values out of the text; the class name is enough to know where to look
        print(f"error: the database refused or can't be reached ({type(exc).__name__})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
