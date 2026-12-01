import { MongoClient, type Db } from "mongodb";

declare global {
  // Keep one client between hot reloads and serverless invocations in this process.
  // eslint-disable-next-line no-var
  var _cieqMongoClientPromise: Promise<MongoClient> | undefined;
}

function getClientPromise() {
  const uri = process.env.MONGODB_URI;
  if (!uri) throw new Error("Set MONGODB_URI in the backend environment.");
  if (!global._cieqMongoClientPromise) {
    const clientPromise = new MongoClient(uri, { maxPoolSize: 10, serverSelectionTimeoutMS: 8000 }).connect();
    global._cieqMongoClientPromise = clientPromise;
  }
  return global._cieqMongoClientPromise;
}

export async function getDb(): Promise<Db> {
  const client = await getClientPromise();
  return client.db(process.env.MONGODB_DB || "cieq_ai");
}

