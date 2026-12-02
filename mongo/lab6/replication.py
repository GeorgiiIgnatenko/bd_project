"""Проверка выборов и подтверждённых данных после возврата узла."""
import time
from datetime import datetime, timezone

from pymongo import ReadPreference

from common import check, connect, database, read, save


def run(client, db, action):
    hello = client.admin.command("hello")
    primary = hello["primary"].split(":")[0]
    if action == "before-failure":
        db.replication_probe.insert_one({"marker": "before", "createdAt": datetime.now(timezone.utc),
                                        "writer": "lab6_app"})
        save("before-failure.json", {"primary": primary, "hello": hello})
    elif action == "after-failure":
        previous = read("before-failure.json")["primary"]
        check(primary != previous, f"новый primary {primary}, прежний {previous}")
        check(db.replication_probe.count_documents({"marker": "before"}) == 1, "majority-запись пережила остановку primary")
        db.replication_probe.insert_one({"marker": "after", "createdAt": datetime.now(timezone.utc),
                                        "writer": "lab6_app"})
        check(db.replication_probe.count_documents({}) == 2, "клиент читает и пишет после выборов")
        save("after-failure.json", {"primary": primary, "hello": hello, "markers": list(db.replication_probe.find())})
    else:
        results = []
        for host in ("mongo1:27017", "mongo2:27017", "mongo3:27017"):
            with connect(host) as direct:
                node = database(direct).with_options(read_preference=ReadPreference.SECONDARY_PREFERRED)
                deadline = time.monotonic() + 90
                while True:
                    state = direct.admin.command("hello")
                    ready = state.get("isWritablePrimary") or state.get("secondary")
                    if ready and node.replication_probe.count_documents({}) == 2:
                        break
                    if time.monotonic() >= deadline:
                        raise RuntimeError(f"Узел {host} не восстановился")
                    time.sleep(1)
                markers = sorted(doc["marker"] for doc in node.replication_probe.find())
                check(markers == ["after", "before"], f"{host} получил обе подтверждённые записи")
                results.append({"host": host, "hello": state, "markers": markers})
        save("restored.json", results)
