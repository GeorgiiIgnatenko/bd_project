"""Последовательные измерения чтения и стоимости одного дополнительного индекса."""
from datetime import datetime, timedelta, timezone
from statistics import median
from time import perf_counter

from bson import Int64, ObjectId
from pymongo import ASCENDING, DESCENDING

from common import check, read, save

COUNT = 60000
REPEATS = 5
DATE = datetime(2026, 10, 1, tzinfo=timezone.utc)
ARTICLE_INDEX = [("source.id", ASCENDING), ("deletedAt", ASCENDING),
                 ("publishedAt", DESCENDING), ("_id", DESCENDING)]
EVENT_INDEX = [("userId", ASCENDING), ("type", ASCENDING),
               ("at", DESCENDING), ("_id", DESCENDING)]


def article(number):
    return {"_id": Int64(number), "canonicalUrl": f"https://news.example/{number}",
            "title": f"Новость {number}", "content": "Текст публикации. " * 32,
            "publishedAt": DATE + timedelta(seconds=number),
            "source": {"id": number % 100 + 1, "name": f"Источник {number % 100 + 1}"},
            "categories": [{"id": 1, "name": "Новости"}], "deletedAt": None}


def query(collection, definition):
    return list(collection.find(definition["filter"]).sort(definition["sort"]).limit(50))


def measure(db, collection, definition, phase):
    expected = query(collection, definition)  # Прогрев вне измерений.
    samples = []
    for repeat in range(REPEATS):
        start = perf_counter()
        actual = query(collection, definition)
        elapsed = (perf_counter() - start) * 1000
        check(actual == expected, f"{collection.name} {phase} результат {repeat + 1}")
        plan = db.command("explain", {
            "find": collection.name, "filter": definition["filter"],
            "sort": dict(definition["sort"]), "limit": 50,
        }, verbosity="executionStats")
        save(f"{collection.name}-{phase}-plan-{repeat + 1}.json", plan)
        stats = plan["executionStats"]
        samples.append({key: stats[key] for key in (
            "executionTimeMillis", "totalDocsExamined", "totalKeysExamined", "nReturned")})
        samples[-1]["clientTimeMillis"] = elapsed
    medians = {key: median(sample[key] for sample in samples) for key in samples[0]}
    return expected, {"samples": samples, "median": medians}


def run(db):
    # Сохраняем исходные карточки fixtures для транзакционного сценария.
    for start in range(10000, 10000 + COUNT, 2000):
        db.articles.insert_many([article(i) for i in range(start, start + 2000)])
        db.article_events.insert_many([
            {"_id": ObjectId(f"{i:024x}"), "articleId": Int64(1000 + i % 2),
             "userId": Int64(i % 1000 + 1), "type": "view" if (i // 1000) % 2 else "click",
             "at": DATE + timedelta(seconds=i)} for i in range(start, start + 2000)
        ])
    definitions = {
        "articles": {"question": "Последние 50 действующих новостей источника 42",
                     "filter": {"source.id": 42, "deletedAt": None},
                     "sort": [("publishedAt", -1), ("_id", -1)], "index": ARTICLE_INDEX},
        "article_events": {"question": "Последние 50 просмотров пользователя 42",
                           "filter": {"userId": Int64(42), "type": "view"},
                           "sort": [("at", -1), ("_id", -1)], "index": EVENT_INDEX},
    }
    results = {"documents_added_per_collection": COUNT, "warmups": 1, "repeats": REPEATS,
               "queries": {}}
    for name, definition in definitions.items():
        collection = db[name]
        before, baseline = measure(db, collection, definition, "before")
        collection.create_index(definition["index"], name="lab6_read")
        after, optimized = measure(db, collection, definition, "after")
        check(before == after and len(after) > 0, f"{name} до/после полностью совпадают")
        check(optimized["median"]["totalDocsExamined"] < baseline["median"]["totalDocsExamined"],
              f"{name} индекс уменьшил просмотр документов")
        results["queries"][name] = {"definition": definition, "before": baseline, "after": optimized}
    save("queries.json", results)
    write_cost(db)


def write_cost(db):
    documents = [article(i) for i in range(100000, 110000)]
    options = db.articles.options()
    measurements = {"without": [], "with": []}
    # Чередуем порядок для уменьшения влияния прогрева; первый цикл не учитываем.
    for repeat in range(REPEATS + 1):
        variants = ["without", "with"] if repeat % 2 == 0 else ["with", "without"]
        for variant in variants:
            name = "write_cost_" + variant
            db.drop_collection(name)
            collection = db.create_collection(name, **options)
            collection.create_index("canonicalUrl", unique=True)
            if variant == "with":
                collection.create_index(ARTICLE_INDEX, name="lab6_read")
            start = perf_counter()
            collection.insert_many(documents, ordered=True)
            elapsed = (perf_counter() - start) * 1000
            check(collection.count_documents({}) == len(documents), f"запись {variant} {repeat}")
            stats = db.command("collStats", name, scale=1)
            row = {"clientTimeMillis": elapsed, "totalIndexSize": stats["totalIndexSize"],
                   "storageSize": stats["storageSize"], "logicalSize": stats["size"],
                   "indexSizes": stats["indexSizes"]}
            if repeat:
                measurements[variant].append(row)
    check(list(db.write_cost_with.find().sort("_id")) == list(db.write_cost_without.find().sort("_id")),
          "наборы измерения записи идентичны")
    save("write-cost.json", {"documents": len(documents), "samples": measurements,
         "median": {variant: {key: median(row[key] for row in rows)
                               for key in ("clientTimeMillis", "totalIndexSize", "storageSize", "logicalSize")}
                    for variant, rows in measurements.items()}})


def storage(db):
    # Вызывается после административного fsync, вне измерения времени вставки.
    result = read("write-cost.json")
    result["after_fsync"] = {}
    for variant in ("without", "with"):
        stats = db.command("collStats", "write_cost_" + variant, scale=1)
        result["after_fsync"][variant] = {key: stats[key] for key in (
            "count", "size", "storageSize", "totalIndexSize", "indexSizes")}
    check(result["after_fsync"]["without"]["count"] == result["after_fsync"]["with"]["count"] == 10000,
          "размер измерен на одинаковом числе документов после fsync")
    save("write-cost.json", result)
