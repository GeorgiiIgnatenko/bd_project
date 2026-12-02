const name = process.env.MONGO_APP_DATABASE;
if (name !== "lab6_check") throw new Error("Запрещена неучебная БД");
globalThis.lab = {
    db: db.getSiblingDB(name),
    check(condition, message) {
        if (!condition) throw new Error(message);
    }
};
if (lab.db.getCollectionNames().includes("articles")) {
    throw new Error("Проверка требует нового стенда");
}
// Используем те же валидаторы и документы, что в лабораторной 5.
load("/workspace/mongo/schema.js");
load("/workspace/mongo/fixtures.js");
