load("/scripts/checks.js");
load("/scripts/pipelines.js");
const stage = "daily_build_" + ObjectId().toHexString();
const builtAt = new Date();
checkCommand(db.createCollection(stage));
try {
  db.article_events.aggregate([...dailyActivity, {$set: {builtAt}},
    {$merge: {into: stage, on: "_id", whenMatched: "replace", whenNotMatched: "insert"}}
  ]).toArray();
  const rows = db.getCollection(stage).find().sort({_id: 1}).toArray();
  checkEqual(rows.reduce((sum, day) => sum + day.events, 0), db.article_events.countDocuments({}));
  checkEqual(rows.reduce((sum, day) => sum + day.views, 0), db.article_events.countDocuments({type: "view"}));
  checkCommand(db.getCollection(stage).renameCollection("daily_activity", true));
  printjson({builtAt, days: rows.length, firstDay: rows[0]});
} finally {
  db.getCollection(stage).drop();
}
