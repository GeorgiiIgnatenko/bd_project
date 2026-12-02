"""Добавление статьи в подборку и регистрация события одной транзакцией."""
from datetime import datetime, timezone

from bson import Int64, ObjectId
from pymongo import ReadPreference
from pymongo.errors import DuplicateKeyError, OperationFailure
from pymongo.read_concern import ReadConcern

from common import WRITE_CONCERN, check, connect, database, save


def add_article(db, session, list_id, event_id):
    """Стабильный event_id позволяет повторить уже завершённую операцию."""
    existing = db.article_events.find_one({"_id": event_id}, session=session)
    if existing:
        check(existing.get("details", {}).get("listId") == list_id, "ID операции принадлежит подборке")
        return
    check(db.articles.find_one({"_id": Int64(1001), "deletedAt": None}, session=session) is not None,
          "добавляемая статья существует")
    result = db.reading_lists.update_one(
        {"_id": list_id, "userId": Int64(1), "items.articleId": {"$ne": Int64(1001)}},
        {"$push": {"items": {"articleId": Int64(1001), "addedAt": datetime(2026, 10, 2, tzinfo=timezone.utc),
                              "note": "Прочитать"}}}, session=session)
    check(result.modified_count == 1, "первая запись транзакции изменила подборку")
    db.article_events.insert_one({
        "_id": event_id, "articleId": Int64(1001), "userId": Int64(1), "type": "click",
        "at": datetime(2026, 10, 2, tzinfo=timezone.utc),
        "details": {"action": "save", "listId": list_id},
    }, session=session)


def transact(client, callback):
    with client.start_session() as session:
        return session.with_transaction(callback, read_concern=ReadConcern("snapshot"),
                                        write_concern=WRITE_CONCERN,
                                        read_preference=ReadPreference.PRIMARY,
                                        max_commit_time_ms=10000)


def snapshot(db, list_id, event_id):
    return {"list": db.reading_lists.find_one({"_id": list_id}),
            "events": list(db.article_events.find({"_id": event_id}))}


def run(client, db):
    results = {}
    with connect() as observer_client:
        observer = database(observer_client)
        for mode in ("commit", "rollback", "transient"):
            list_id, event_id = ObjectId(), ObjectId()
            db.reading_lists.insert_one({"_id": list_id, "userId": Int64(1), "name": "На выходные", "items": []})
            before = snapshot(observer, list_id, event_id)
            attempts = []

            def operation(session):
                attempts.append({"attempt": len(attempts) + 1})
                db.reading_lists.find_one({"_id": list_id}, session=session)
                # Только тестовая инъекция: другая сессия пишет после snapshot.
                if mode == "transient" and len(attempts) == 1:
                    observer.reading_lists.update_one({"_id": list_id}, {"$set": {"name": "Изменено другой сессией"}})
                try:
                    add_article(db, session, list_id, event_id)
                    check(snapshot(observer, list_id, event_id)["events"] == [], "событие невидимо до commit")
                    check(observer.reading_lists.find_one({"_id": list_id})["items"] == [],
                          "изменение подборки невидимо до commit")
                    if mode == "rollback":
                        # Ошибка после обеих записей также обязана отменить транзакцию.
                        raise ValueError("Контролируемая отмена")
                except OperationFailure as error:
                    attempts[-1].update(code=error.code, labels=error.details.get("errorLabels", []))
                    raise

            if mode == "rollback":
                try:
                    transact(client, operation)
                except ValueError as error:
                    check(str(error) == "Контролируемая отмена", "ожидаемая отмена")
                else:
                    raise AssertionError("Отмена не произошла")
                check(snapshot(observer, list_id, event_id) == before, "откат обеих записей")
            else:
                transact(client, operation)
                check(len(observer.reading_lists.find_one({"_id": list_id})["items"]) == 1
                      and observer.article_events.count_documents({"_id": event_id}) == 1,
                      "commit сохранил статью и ровно одно событие")
                committed = snapshot(observer, list_id, event_id)
                transact(client, lambda session: add_article(db, session, list_id, event_id))
                check(snapshot(observer, list_id, event_id) == committed, "повтор ID операции не создаёт дубликаты")
            if mode == "transient":
                check(len(attempts) == 2 and attempts[0].get("code") == 112
                      and "TransientTransactionError" in attempts[0].get("labels", []),
                      "настоящий WriteConflict привёл к повтору callback")
                check(observer.reading_lists.find_one({"_id": list_id})["name"] == "Изменено другой сессией",
                      "повтор сохранил изменение конкурирующей сессии")
            results[mode] = {"before": before, "after": snapshot(observer, list_id, event_id), "attempts": attempts}
        results["failure_between_writes"] = failure_between_writes(client, db, observer)
    save("transactions.json", results)


def failure_between_writes(client, db, observer):
    list_id, event_id = ObjectId(), ObjectId()
    db.reading_lists.insert_one({"_id": list_id, "userId": Int64(1), "name": "Проверка отказа", "items": []})
    db.article_events.insert_one({"_id": event_id, "articleId": Int64(1001), "userId": Int64(1),
                                 "type": "click", "at": datetime.now(timezone.utc)})
    before = snapshot(observer, list_id, event_id)

    def operation(session):
        result = db.reading_lists.update_one({"_id": list_id}, {"$push": {"items": {
            "articleId": Int64(1001), "addedAt": datetime.now(timezone.utc)}}}, session=session)
        check(result.modified_count == 1, "инъекция ошибки после успешного первого шага")
        check(len(db.reading_lists.find_one({"_id": list_id}, session=session)["items"]) == 1,
              "первая запись видна внутри транзакции")
        check(snapshot(observer, list_id, event_id) == before, "независимый клиент не видит частичный результат")
        db.article_events.insert_one(before["events"][0], session=session)  # Настоящая ошибка unique _id.

    try:
        transact(client, operation)
    except DuplicateKeyError as error:
        check(error.code == 11000, "второй шаг отклонён с кодом 11000")
    else:
        raise AssertionError("Второй шаг неожиданно завершился успешно")
    after = snapshot(observer, list_id, event_id)
    check(after == before, "после ошибки обе коллекции точно совпали с исходным состоянием")
    return {"before": before, "after": after, "error_code": 11000}
