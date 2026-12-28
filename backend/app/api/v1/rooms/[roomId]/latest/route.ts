import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { errorResponse, enforceRateLimit, requireRoomUser } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const user = await requireRoomUser(request, roomId);
    enforceRateLimit(`user:${user.uid}:latest`, 120);
    const event = await (await getDb()).collection("events").find({ room_id: roomId, event_type: "telemetry" }).sort({ observed_at: -1, event_id: -1 }).limit(1).next();
    if (!event) return apiResponse({ item: null, source: "none", stale: true }, 200, request);
    const observed = Date.parse(event.observed_at);
    return apiResponse({ item: event, source: event.source, stale: !Number.isFinite(observed) || Date.now() - observed > 30_000 }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
