"""Подключение приложения и сохранение проверяемых результатов."""
import os
from pathlib import Path

from bson import json_util
from pymongo import MongoClient, ReadPreference
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

ARTIFACTS = Path("/artifacts")
DATABASE = os.environ["MONGO_APP_DATABASE"]
if DATABASE != "lab6_check":
    raise ValueError("Запрещена неучебная БД")

WRITE_CONCERN = WriteConcern(w="majority", j=True, wtimeout=10000)


def connect(host=None):
    options = dict(
        username=os.environ["MONGO_APP_USERNAME"],
        password=os.environ["MONGO_APP_PASSWORD"], authSource=DATABASE,
        serverSelectionTimeoutMS=45000, connectTimeoutMS=5000,
        socketTimeoutMS=60000, retryWrites=True, appname="lab6",
    )
    if host:
        return MongoClient(host, directConnection=True, **options)
    return MongoClient("mongodb://mongo1:27017,mongo2:27017,mongo3:27017/",
                       replicaSet="rs0", **options)


def database(client):
    return client.get_database(DATABASE, read_concern=ReadConcern("majority"),
                               write_concern=WRITE_CONCERN,
                               read_preference=ReadPreference.PRIMARY)


def check(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS " + message, flush=True)


def save(name, value):
    (ARTIFACTS / name).write_text(json_util.dumps(value, indent=2, ensure_ascii=False))


def read(name):
    return json_util.loads((ARTIFACTS / name).read_text())
