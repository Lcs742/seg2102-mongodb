"""Initialize a NEW dedicated localhost lab. Never targets port 27017."""
from __future__ import annotations
import json
from pathlib import Path
import secrets
import time

from pymongo import MongoClient
from pymongo.errors import OperationFailure, PyMongoError

BASE = Path(__file__).resolve().parent
LOCAL = BASE / ".local"
CREDS = LOCAL / "credentials.json"
DATABASES = tuple(f"seg2102_{m}" for m in ("embedded", "referenced", "hybrid_5", "hybrid_20", "hybrid_100"))


def connect(user=None, password=None):
    opts = dict(host="localhost", port=27018, directConnection=True,
                serverSelectionTimeoutMS=5000, appname="SEG2102-bootstrap")
    if user:
        opts.update(username=user, password=password, authSource="admin")
    return MongoClient(**opts)


def main():
    LOCAL.mkdir(exist_ok=True)
    if CREDS.exists():
        print("Credentials already exist. Checking the existing lab; no users changed.")
        saved = json.loads(CREDS.read_text())
        account = saved["accounts"]["benchmark"]
        with connect(account["username"], account["password"]) as client:
            client.admin.command("ping")
            print("Lab is reachable. Next: python study.py pilot")
        return
    secrets_file = LOCAL / "bootstrap-recovery.json"
    if secrets_file.exists():
        accounts = json.loads(secrets_file.read_text())
    else:
        accounts = {name: {"username": f"seg2102_{name}",
                           "password": secrets.token_urlsafe(30)}
                    for name in ("admin", "benchmark", "reader", "writer")}
        secrets_file.write_text(json.dumps(accounts, indent=2))
    with connect() as initial:
        try:
            initial.admin.command("replSetInitiate", {
                "_id": "seg2102", "members": [{"_id": 0, "host": "localhost:27018"}]})
            print("Replica set initialized.")
        except OperationFailure as exc:
            if exc.code not in (23, 13):
                raise
        for _ in range(60):
            if initial.admin.command("hello").get("isWritablePrimary"):
                break
            time.sleep(.5)
        else:
            raise RuntimeError("No primary elected within 30 seconds. Read the MongoDB window.")
        admin = accounts["admin"]
        try:
            initial.admin.command("createUser", admin["username"], pwd=admin["password"],
                                  roles=[{"role": "root", "db": "admin"}])
        except OperationFailure as exc:
            if exc.code not in (13, 51003):
                raise
    with connect(admin["username"], admin["password"]) as client:
        client.admin.command("ping")
        for name, role_names in (("benchmark", ["readWrite", "dbAdmin"]),
                                 ("reader", ["read"]), ("writer", ["readWrite"])):
            item = accounts[name]
            roles = [{"role": role, "db": db} for db in DATABASES for role in role_names]
            try:
                client.admin.command("createUser", item["username"], pwd=item["password"], roles=roles)
            except OperationFailure as exc:
                if exc.code != 51003:
                    raise
        CREDS.write_text(json.dumps({"host": "localhost", "port": 27018,
                                    "replica_set": "seg2102", "accounts": accounts}, indent=2))
        secrets_file.unlink(missing_ok=True)
    print("Authenticated lab ready. Credentials stay in ignored .local/credentials.json.")
    print("Next: python study.py pilot")


if __name__ == "__main__":
    try:
        main()
    except (PyMongoError, RuntimeError) as exc:
        raise SystemExit(f"Bootstrap stopped: {type(exc).__name__}: {exc}")
