"""Provision an administrator from a trusted local terminal only."""
import secrets
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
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
    engine = connect()
    print("Create an Andaaza administrator on", engine.name)
    email = input("New admin email: ").strip()
    password = getpass("New password (12 to 128 characters): ")
    if password != getpass("Confirm password: "):
        raise SystemExit("Passwords do not match.")
    try:
        initialize(engine)
        with Session(engine) as db:
            create_admin(db, email, password)
    except ValidationError:
        raise SystemExit("Use a valid email and a password of 12 to 128 characters.") from None
    except IntegrityError:
        raise SystemExit("Account already exists. Use a new email address.") from None
    print("Administrator created. Log in at http://127.0.0.1:8000/")


if __name__ == "__main__":
    main()
