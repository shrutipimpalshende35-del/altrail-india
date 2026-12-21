"""Create a local administrator using a password entered interactively."""

from getpass import GetPassWarning, getpass
import warnings

from database.db import DATABASE, initialize
from .auth import register


def main() -> int:
    name = input("Administrator name: ")
    email = input("Administrator email: ")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Administrator password: ")
            confirmation = getpass("Confirm password: ")
    except (GetPassWarning, EOFError):
        print("Open an interactive terminal that can hide password input.")
        return 1
    if password != confirmation:
        print("Passwords must match.")
        return 1
    initialize()
    try:
        register(DATABASE, name, email, password, role="admin")
    except ValueError as error:
        print(error)
        return 1
    print("Local administrator created.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
