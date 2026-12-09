load("/scripts/checks.js");
function requireEnvironmentVariable(name) {
  const value = process.env[name];

  if (!value) {
    throw new Error(`${name} is required`);
  }

  return value;
}

const shard1ReplicaSet = requireEnvironmentVariable("MONGO_SHARD1_REPLICA_SET");
const shard2ReplicaSet = requireEnvironmentVariable("MONGO_SHARD2_REPLICA_SET");
const applicationDatabaseName = requireEnvironmentVariable("MONGO_APP_DATABASE");
const applicationUsername = requireEnvironmentVariable("MONGO_APP_USERNAME");
const applicationPassword = requireEnvironmentVariable("MONGO_APP_PASSWORD");
const analystUsername = requireEnvironmentVariable("MONGO_ANALYST_USERNAME");
const analystPassword = requireEnvironmentVariable("MONGO_ANALYST_PASSWORD");
if (applicationDatabaseName !== "lab7_news") throw new Error("Неверное имя учебной базы");
const adminDatabase = db.getSiblingDB("admin");

function addShardIfMissing(shardName, connectionString) {
  const shards = adminDatabase.runCommand({ listShards: 1 }).shards;

  if (!shards.some((shard) => shard._id === shardName)) {
    checkCommand(adminDatabase.runCommand({
      addShard: connectionString,
      name: shardName
    }));
  }
}

addShardIfMissing("shard1", `${shard1ReplicaSet}/shard1:27017`);
addShardIfMissing("shard2", `${shard2ReplicaSet}/shard2:27017`);

const applicationDatabase = db.getSiblingDB(applicationDatabaseName);

if (applicationDatabase.getUser(applicationUsername)) {
  applicationDatabase.updateUser(applicationUsername, {
    pwd: applicationPassword,
    roles: [{ role: "readWrite", db: applicationDatabaseName }]
  });
} else {
  applicationDatabase.createUser({
    user: applicationUsername,
    pwd: applicationPassword,
    roles: [{ role: "readWrite", db: applicationDatabaseName }]
  });
}

if (applicationDatabase.getUser(analystUsername)) {
  applicationDatabase.updateUser(analystUsername, {
    pwd: analystPassword,
    roles: [{ role: "read", db: applicationDatabaseName }]
  });
} else {
  applicationDatabase.createUser({
    user: analystUsername,
    pwd: analystPassword,
    roles: [{ role: "read", db: applicationDatabaseName }]
  });
}

// Фиксируем размещение учебных диапазонов перед загрузкой документов.
checkCommand(adminDatabase.runCommand({enableSharding: applicationDatabaseName, primaryShard: "shard1"}));
sh.stopBalancer();
for (const [name, key] of [["article_events", "hashed"], ["events_ranged", 1]]) {
  const ns = applicationDatabaseName + "." + name;
  const collection = applicationDatabase.getCollection(name);
  collection.createIndex({articleId: key});
  const metadata = db.getSiblingDB("config").collections;
  if (!metadata.findOne({_id: ns, unsplittable: {$ne: true}})) {
    const command = {shardCollection: ns, key: {articleId: key}};
    if (key === "hashed") command.numInitialChunks = 4;
    checkCommand(adminDatabase.runCommand(command));
  }
  if (key === 1) {
    const chunks = db.getSiblingDB("config").chunks;
    const uuid = metadata.findOne({_id: ns}).uuid;
    const middle = {articleId: NumberLong("501")};
    if (!chunks.findOne({uuid, min: middle})) checkCommand(sh.splitAt(ns, middle));
    if (chunks.findOne({uuid, min: middle}).shard !== "shard2") {
      checkCommand(sh.moveChunk(ns, middle, "shard2"));
    }
  }
}
