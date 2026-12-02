"""Точки входа сценариев официального драйвера."""
import argparse

import pymongo

import benchmark
import bulk
import replication
import transactions
from common import connect, database, save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["benchmark", "storage", "bulk", "transactions", "before-failure", "after-failure", "restored"])
    action = parser.parse_args().action
    with connect() as client:
        db = database(client)
        if action == "benchmark":
            save("versions.json", {"MongoDB": client.server_info()["version"], "PyMongo": pymongo.version})
            benchmark.run(db)
        elif action == "storage":
            benchmark.storage(db)
        elif action == "bulk":
            bulk.run(db)
        elif action == "transactions":
            transactions.run(client, db)
        else:
            replication.run(client, db, action)
    print("PASS " + action)


if __name__ == "__main__":
    main()
