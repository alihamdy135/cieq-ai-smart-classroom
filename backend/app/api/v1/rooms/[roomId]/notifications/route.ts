import type { Document } from "mongodb";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { errorResponse, enforceRateLimit, requireRoomUser } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const user = await requireRoomUser(request, roomId);
    enforceRateLimit(`user:${user.uid}:notifications`, 120);
    const url = new URL(request.url);
    const rawLimit = Number(url.searchParams.get("limit") || 50);
    const limit = Number.isInteger(rawLimit) ? Math.min(100, Math.max(1, rawLimit)) : 50;
    const query: Document = { room_id: roomId };
    const code = url.searchParams.get("code");
    if (code && ["high_temperature", "poor_air_quality", "excessive_noise", "sensor_failure", "safety_blocked"].includes(code)) query.code = code;
    const status = url.searchParams.get("status");
    if (status === "active" || status === "resolved") query.status = status;
    const items = await (await getDb()).collection("notifications")
      .find(query).sort({ observed_at: -1, notification_id: -1 }).limit(limit).toArray();
    return apiResponse({ items, limit, room_id: roomId }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
