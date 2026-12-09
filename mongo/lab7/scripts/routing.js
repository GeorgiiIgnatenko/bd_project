load("/scripts/checks.js");
const shardNames = ["shard1", "shard2"];
for (const name of ["article_events", "events_ranged"]) {
  const collection = db.getCollection(name);
  const distribution = collection.aggregate([
    {$collStats: {storageStats: {}}},
    {$project: {_id: 0, shard: 1, documents: "$storageStats.count",
      storageBytes: "$storageStats.storageSize", indexBytes: "$storageStats.totalIndexSize"}},
    {$sort: {shard: 1}}
  ]).toArray();
  printjson({collection: name, distribution});
  checkEqual(distribution.map(row => row.shard), shardNames);
  assert(distribution.every(row => Number(row.documents) > 0));
  checkEqual(distribution.reduce((sum, row) => sum + Number(row.documents), 0), 70000);
  const ranged = name === "events_ranged";
  const cases = [
    ["точный ID", {articleId: NumberLong("42"), type: "view"}, 1, 56],
    ["только тип", {type: "view"}, 2, 56070],
    ["диапазон 41–50", {articleId: {$gte: NumberLong("41"), $lte: NumberLong("50")}}, ranged ? 1 : 2, 700]
  ];
  for (const [label, filter, expectedCount, expectedRows] of cases) {
    for (let run = 1; run <= 3; run++) {
      const stats = collection.find(filter).explain("executionStats").executionStats;
      const shards = stats.executionStages.shards.map(entry => entry.shardName).sort();
      printjson({label, run, shards, nReturned: stats.nReturned, totalDocsExamined: stats.totalDocsExamined,
        totalKeysExamined: stats.totalKeysExamined, executionTimeMillis: stats.executionTimeMillis});
      checkEqual(shards.length, expectedCount, name + ": " + label);
      assert(shards.every(shard => shardNames.includes(shard)));
      if (expectedCount === 2) checkEqual(shards, shardNames);
      checkEqual(stats.nReturned, expectedRows);
    }
  }
}
print("PASS маршрутизация шести запросов через mongos");
