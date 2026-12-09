load("/scripts/checks.js");
load("/scripts/pipelines.js");
const saved = db.reading_lists.aggregate(savedArticles).toArray();
const overview = db.article_events.aggregate(weeklyOverview).toArray()[0];
const top = db.article_events.aggregate(weeklyTop).toArray();
printjson({saved, overview, top});
checkEqual(saved.map(row => [Number(row._id), row.title, row.lists]),
  [[1, "Новость 1", 2], [2, "Новость 2", 1]]);
checkEqual(overview.byType.map(row => [row._id, row.events]), [["click", 13930], ["view", 56070]]);
checkEqual(overview.audience[0].users, 500);
checkEqual(top.map(row => [Number(row._id), row.views]), [[1,70],[2,70],[3,70],[4,70],[5,70]]);
