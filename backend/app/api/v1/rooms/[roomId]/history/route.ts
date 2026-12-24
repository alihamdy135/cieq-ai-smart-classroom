import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { errorResponse, enforceRateLimit, parseDate, requireRoomUser } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const user = await requireRoomUser(request, roomId);
    enforceRateLimit(`user:${user.uid}:history`, 60);
    const url = new URL(request.url);
    const limitRaw = Number(url.searchParams.get("limit") || 50);
    const limit = Number.isFinite(limitRaw) ? Math.max(1, Math.min(100, Math.floor(limitRaw))) : 50;
    const from = parseDate(url.searchParams.get("from"), "from");
    const to = parseDate(url.searchParams.get("to"), "to");
    if (from && to && from > to) return apiResponse({ error: { code: "invalid_range", message: "from must be before to", request_id: crypto.randomUUID() } }, 422, request);
    const query: Record<string, unknown> = { room_id: roomId, event_type: "telemetry" };
    const range: Record<string, Date> = {};
    if (from) range.$gte = from;
    if (to) range.$lte = to;
    if (Object.keys(range).length) query.observed_at = Object.fromEntries(Object.entries(range).map(([key, value]) => [key, value.toISOString()]));
    const cursor = url.searchParams.get("cursor");
    if (cursor) {
      const decoded = Buffer.from(cursor, "base64url").toString("utf8").split("\n");
      const cursorDate = decoded[0];
      const cursorId = decoded[1];
      if (!cursorDate || !cursorId || !Number.isFinite(Date.parse(cursorDate))) return apiResponse({ error: { code: "invalid_cursor", message: "Cursor is invalid", request_id: crypto.randomUUID() } }, 422, request);
      query.$or = [{ observed_at: { $lt: cursorDate } }, { observed_at: cursorDate, event_id: { $lt: cursorId } }];
    }
    const items = await (await getDb()).collection("events").find(query).sort({ observed_at: -1, event_id: -1 }).limit(limit + 1).toArray();
    const hasMore = items.length > limit;
    const page = hasMore ? items.slice(0, limit) : items;
    const last = page.at(-1);
    const nextCursor = hasMore && last ? Buffer.from(`${last.observed_at}\n${last.event_id}`).toString("base64url") : null;
    return apiResponse({ items: page, next_cursor: nextCursor, has_more: hasMore }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
