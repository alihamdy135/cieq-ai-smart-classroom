import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";

export const runtime = "nodejs";

export async function GET(request: Request) {
  try {
    const db = await getDb();
    await db.command({ ping: 1 });
    return apiResponse({ ok: true, service: "cieq-ai-api", database: "connected", time: new Date().toISOString() }, 200, request);
  } catch (error) {
    const message = error instanceof Error ? error.message : "Database unavailable";
    return apiResponse({ ok: false, service: "cieq-ai-api", database: "disconnected", error: message }, 503, request);
  }
}

export async function OPTIONS() { return optionsResponse(); }

