import { apiResponse, optionsResponse } from "@/lib/http";
import { ApiError, errorResponse, requireDevice, requireRoomUser } from "@/lib/v1";
import { getDb } from "@/lib/mongodb";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  if (new URL(request.url).searchParams.get("detailed") !== "1") {
    return apiResponse({ ok: true, service: "cieq-ai-api", status: "alive", contract_version: "1.0" }, 200, request);
  }
  try {
    let authorized = false;
    try { await requireDevice(request); authorized = true; } catch (error) { if (!(error instanceof ApiError)) throw error; }
    if (!authorized) {
      const room = new URL(request.url).searchParams.get("room_id") || "__health__";
      try { await requireRoomUser(request, room, ["admin"]); authorized = true; } catch (error) { if (!(error instanceof ApiError)) throw error; }
    }
    if (!authorized) throw new ApiError(401, "unauthenticated", "Detailed readiness requires authentication.");
    const db = await getDb();
    await db.command({ ping: 1 });
    return apiResponse({ ok: true, service: "cieq-ai-api", status: "ready", database: "connected", contract_version: "1.0", time: new Date().toISOString() }, 200, request);
  } catch (error) {
    return errorResponse(request, error);
  }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
