"""Provision an administrator from a trusted local terminal only."""
import argparse
import secrets
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from .auth import Credentials, hasher
from .db import Account, Guest, connect, initialize


def create_admin(db, email, password):
    data = Credentials(email=email, password=password)
    key = secrets.token_hex(32)
    db.add(Guest(token=key))
    db.flush()
    db.add(Account(id=key, role="admin", name="Administrator",
                   email=data.email.lower(), password_hash=hasher.hash(data.password)))
    db.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--neon", action="store_true", help="Prompt privately for a Neon connection string")
    args = parser.parse_args()
    if args.neon:
        url = getpass("Neon PostgreSQL URL (hidden): ").strip().replace("postgres://", "postgresql://", 1)
        if not url.startswith(("postgresql://","postgresql+psycopg://")):
            raise SystemExit("A PostgreSQL connection URL is required.")
        try:
            engine = connect(url)
        except (SQLAlchemyError, ValueError):
            raise SystemExit("Check the PostgreSQL URL.") from None
    else:
        engine = connect()
    print("Create an Andaaza administrator on", engine.name)
    email = input("New admin email: ").strip()
    password = getpass("New password (12 to 128 characters): ")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")
    try:
        if not args.neon:
            initialize(engine)
        with Session(engine) as db:
            create_admin(db, email, password)
    except ValidationError:
        raise SystemExit("Use a valid email and a password of 12 to 128 characters.") from None
    except IntegrityError:
        raise SystemExit("Account already exists. Use a new email address.") from None
    except SQLAlchemyError:
        raise SystemExit("Could not create the administrator. Check the database connection and existing schema.") from None
    print("Administrator created. Use the normal login form on the site connected to this database.")


if __name__ == "__main__":
    main()
