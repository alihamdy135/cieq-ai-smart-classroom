import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  const roomId = new URL(request.url).searchParams.get("roomId") || "classroom-01";
  try {
    const db = await getDb();
    const row = await db.collection("telemetry").find({ roomId }).sort({ recordedAt: -1 }).limit(1).next();
    return apiResponse({ item: row ? { ...row, _id: row._id.toString() } : null }, 200, request);
  } catch (error) {
    return apiResponse({ error: error instanceof Error ? error.message : "Unable to read telemetry" }, 503, request);
  }
}

export async function OPTIONS() { return optionsResponse(); }

