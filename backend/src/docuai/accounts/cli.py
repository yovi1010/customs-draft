"""Admin CLI. Creates a company and its admin user (there is no self sign-up).

    uv run python -m docuai.accounts.cli create-company --name "Acme Customs" --admin admin
    docker compose exec api python -m docuai.accounts.cli create-company --name ... --admin ...

The password is read without echo, or from stdin with --password-stdin.
"""

import argparse
import asyncio
import getpass
import sys

from docuai.accounts.passwords import WeakPasswordError, check_strength
from docuai.accounts.service import UsernameTakenError, create_company_with_admin
from docuai.db.engine import get_engine, get_sessionmaker


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")  # a file written on Windows ends in \r\n
    first = getpass.getpass("Admin password: ")
    if getpass.getpass("Repeat password: ") != first:
        raise SystemExit("passwords do not match")
    return first


async def _create_company(name: str, admin: str, password: str) -> None:
    async with get_sessionmaker()() as db:
        user = await create_company_with_admin(
            db, company_name=name, username=admin, password=password
        )
    await get_engine().dispose()
    print(f"created company {user.company_id} with admin {user.username} ({user.user_id})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="docuai.accounts.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-company", help="create a company and its admin user")
    create.add_argument("--name", required=True, help="company name")
    create.add_argument("--admin", required=True, help="admin username")
    create.add_argument(
        "--password-stdin", action="store_true", help="read the password from stdin"
    )
    args = parser.parse_args(argv)

    password = _read_password(args.password_stdin)
    try:
        check_strength(password)
        asyncio.run(_create_company(args.name, args.admin, password))
    except (WeakPasswordError, UsernameTakenError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
