// load() и драйвер могут создавать массивы в разных JS-контекстах mongosh.
// Сравниваем значения BSON, включая типы Date, Long и ObjectId.
globalThis.checkEqual = (actual, expected, message) => {
  require("node:assert/strict").strictEqual(
    EJSON.stringify(actual, {relaxed: false}), EJSON.stringify(expected, {relaxed: false}), message
  );
};
globalThis.checkCommand = result => {
  if (!result || result.ok !== 1) throw new Error("Ошибка команды MongoDB: " + result?.errmsg);
};
