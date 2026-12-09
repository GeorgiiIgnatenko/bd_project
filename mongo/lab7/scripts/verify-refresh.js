load("/scripts/checks.js");
function snapshot() {
  return db.daily_activity.find({}, {builtAt: 0}).sort({_id: 1}).toArray();
}
const before = snapshot();
checkEqual(before.length, 7);
for (const [index, day] of before.entries()) {
  checkEqual(day._id.getTime(), Date.UTC(2026, 9, 1 + index));
  checkEqual(day.events, 10000);
  checkEqual(day.views, 8010);
}
// Контроль исчезнувшей группы: полная публикация должна убрать лишнюю строку.
db.daily_activity.insertOne({_id: ISODate("2000-01-01"), events: 1, views: 1});
load("/scripts/refresh.js");
checkEqual(snapshot(), before);
print("PASS повторное перестроение, контроль сумм и удаление устаревшей группы");
