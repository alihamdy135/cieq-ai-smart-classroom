import { MongoClient } from "mongodb";
import { ensureIndexes } from "../lib/v1";

const uri = process.env.MONGODB_URI;
if (!uri) throw new Error("MONGODB_URI must be set before running the database migration.");
const client = new MongoClient(uri, { maxPoolSize: 2, serverSelectionTimeoutMS: 8000 });
try {
  await client.connect();
  const db = client.db(process.env.MONGODB_DB || "cieq_ai");
  await ensureIndexes(db);
  await db.collection("schema_migrations").updateOne(
    { migration_id: "0002-window-profile-mobile-noise" },
    { $setOnInsert: { migration_id: "0002-window-profile-mobile-noise", applied_at: new Date(), contract_version: "1.0" } },
    { upsert: true },
  );
  await db.collection("schema_migrations").updateOne(
    { migration_id: "0003-teacher-messages" },
    { $setOnInsert: { migration_id: "0003-teacher-messages", applied_at: new Date(), contract_version: "1.0" } },
    { upsert: true },
  );
  process.stdout.write(`CIEQ contract v1 indexes ready for database ${db.databaseName}.\n`);
} finally {
  await client.close();
}
