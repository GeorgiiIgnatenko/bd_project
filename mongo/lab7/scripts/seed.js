load("/scripts/checks.js");
// Один и тот же синтетический поток в обеих коллекциях, стабильные ключи при повторе.
checkEqual(db.getName(), "lab7_news");
const cards = db.articles.initializeUnorderedBulkOp();
for (let id = 1; id <= 1000; id++) {
  const articleId = NumberLong(String(id));
  cards.find({_id: articleId}).upsert().replaceOne({
    _id: articleId, title: "Новость " + id, content: "Учебная публикация",
    canonicalUrl: "https://news.example/" + id, publishedAt: ISODate("2026-10-01"),
    source: {id: NumberInt(1), name: "Редакция"},
    categories: [{id: NumberInt(1), name: "Новости"}], deletedAt: null
  });
}
cards.execute();
for (const [owner, ids] of [[1, [1, 2]], [2, [1]]]) {
  const id = ObjectId(String(owner).padStart(24, "0"));
  db.reading_lists.replaceOne({_id: id}, {
    _id: id, userId: NumberLong(String(owner)), name: "Избранное недели",
    items: ids.map(n => ({articleId: NumberLong(String(n)), addedAt: ISODate("2026-10-01")}))
  }, {upsert: true});
}
const firstDay = Date.UTC(2026, 9, 1);
for (const name of ["article_events", "events_ranged"]) {
  const events = db.getCollection(name);
  const initial = events.countDocuments({}) === 0;
  for (let round = 0; round < 70; round++) {
    const documents = [];
    for (let id = 1; id <= 1000; id++) {
      const serial = round * 1000 + id;
      const isView = id <= 5 || (round + id) % 5 !== 0;
      documents.push({
        _id: ObjectId(serial.toString(16).padStart(24, "0")), articleId: NumberLong(String(id)),
        userId: NumberLong(String(1 + serial % 500)), type: isView ? "view" : "click",
        at: new Date(firstDay + Math.floor(round / 10) * 86400000 + ((round % 10) * 1000 + id) * 1000)
      });
    }
    if (initial) events.insertMany(documents, {ordered: false});
    else events.bulkWrite(documents.map(doc => ({replaceOne: {
      filter: {_id: doc._id, articleId: doc.articleId}, replacement: doc, upsert: true
    }})), {ordered: false});
  }
  checkEqual(events.countDocuments({}), 70000);
  print(name + " — 70 000 событий");
}
