// В mongosh: load("/scripts/pipelines.js"), затем db.article_events.aggregate(weeklyTop).
globalThis.savedArticles = [
  {$unwind: "$items"},
  {$group: {_id: "$items.articleId", lists: {$sum: 1}}},
  {$lookup: {from: "articles", localField: "_id", foreignField: "_id", as: "card"}},
  {$unwind: "$card"},
  {$project: {lists: 1, title: "$card.title"}},
  {$sort: {lists: -1, _id: 1}}
];
const week = {at: {$gte: ISODate("2026-10-01"), $lt: ISODate("2026-10-08")}};
globalThis.weeklyOverview = [
  {$match: week},
  {$facet: {
    byType: [{$group: {_id: "$type", events: {$sum: 1}}}, {$sort: {_id: 1}}],
    audience: [{$match: {userId: {$ne: null}}}, {$group: {_id: "$userId"}}, {$count: "users"}]
  }}
];
globalThis.weeklyTop = [
  {$match: {...week, type: "view"}},
  {$group: {_id: "$articleId", views: {$sum: 1}}},
  {$sort: {views: -1, _id: 1}}, {$limit: 5}
];
globalThis.dailyActivity = [
  {$group: {_id: {$dateTrunc: {date: "$at", unit: "day", timezone: "UTC"}},
    events: {$sum: 1}, views: {$sum: {$cond: [{$eq: ["$type", "view"]}, 1, 0]}}}}
];
