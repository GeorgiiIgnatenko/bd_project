"""Независимые операции импорта и восстановление после частичного отказа."""
from bson import BSON, Int64
from pymongo import InsertOne, UpdateOne
from pymongo.errors import BulkWriteError

from benchmark import article
from common import check, save


def run(db):
    results = []
    collection = db.articles
    for ordered in (True, False):
        collection.delete_many({"_id": {"$gte": Int64(900001)}})
        collection.insert_one(article(900001))
        operations = [
            InsertOne(article(900002)),
            InsertOne(article(900001)),  # Уже загруженная новость, ожидается 11000.
            InsertOne(article(900003)),
            UpdateOne({"_id": Int64(900001)}, {"$set": {"title": "Исправленный заголовок"}}),
        ]
        try:
            collection.bulk_write(operations, ordered=ordered)
        except BulkWriteError as error:
            details = error.details
            check([(item["index"], item["code"]) for item in details["writeErrors"]] == [(1, 11000)],
                  f"ordered={ordered} точная ошибка второй операции")
            check(not details.get("writeConcernErrors"), "ошибок подтверждения записи нет")
        else:
            raise AssertionError("Ожидаемая ошибка bulk отсутствует")
        actual = list(collection.find({"_id": {"$gte": Int64(900001)}}).sort("_id"))
        expected = [article(900001), article(900002)]
        if not ordered:
            expected[0]["title"] = "Исправленный заголовок"
            expected.append(article(900003))
        # BSON date читается с UTC через явную нормализацию JSON при сохранении;
        # здесь сравниваем по BSON-кодированию, не по timezone объекта Python.
        check([BSON.encode(doc) for doc in actual] == [BSON.encode(doc) for doc in expected],
              f"ordered={ordered} полное состояние после частичной ошибки")
        recovery = []
        if ordered:
            recovery = operations[2:]
            collection.bulk_write(recovery, ordered=True)
        check(collection.count_documents({"_id": {"$gte": Int64(900001)}}) == 3
              and collection.find_one({"_id": Int64(900001)})["title"] == "Исправленный заголовок",
              "восстановление завершило применимые операции")
        results.append({"ordered": ordered, "error": details, "after_error": actual,
                        "recovery_operations": len(recovery),
                        "after_recovery": list(collection.find({"_id": {"$gte": Int64(900001)}}).sort("_id"))})
    save("bulk.json", results)
