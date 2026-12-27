import type { Document } from "mongodb";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, ensureIndexes, errorResponse, enforceRateLimit } from "@/lib/v1";
import { publicTelemetry } from "@/lib/public-telemetry";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const WINDOWS: Record<string, number> = {
  "1m": 60_000, "5m": 300_000, "15m": 900_000,
  "1h": 3_600_000, "24h": 86_400_000, "7d": 604_800_000,
};

function parseCursor(value: string | null) {
  if (!value) return null;
  try {
    const parsed = JSON.parse(Buffer.from(value, "base64url").toString("utf8")) as { at?: unknown; id?: unknown };
    if (typeof parsed.at !== "string" || !Number.isFinite(Date.parse(parsed.at)) || typeof parsed.id !== "string") throw new Error();
    return { at: parsed.at, id: parsed.id };
  } catch {
    throw new ApiError(422, "invalid_cursor", "History cursor is invalid.");
  }
}

export async function GET(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const publicRoomId = process.env.CIEQ_PUBLIC_ROOM_ID || "room-001";
    if (roomId !== publicRoomId) throw new ApiError(404, "not_found", "Public classroom data is not enabled for this room.");
    const forwardedFor = request.headers.get("x-vercel-forwarded-for")
      || request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || "unknown";
    enforceRateLimit(`public-history:${forwardedFor}`, 60);

    const url = new URL(request.url);
    const requestedFrom = url.searchParams.get("from");
    const requestedTo = url.searchParams.get("to");
    let windowKey = url.searchParams.get("window") || "24h";
    let start: number;
    let end: number;
    let rangeMs: number;
    if (requestedFrom || requestedTo) {
      start = requestedFrom ? Date.parse(requestedFrom) : Number.NaN;
      end = requestedTo ? Date.parse(requestedTo) : Number.NaN;
      if (!Number.isFinite(start) || !Number.isFinite(end) || start > end) throw new ApiError(422, "invalid_range", "from and to must be an ordered ISO-8601 range.");
      rangeMs = end - start;
      if (rangeMs > 604_800_000) throw new ApiError(422, "range_too_large", "Public history is limited to seven days per request.");
      windowKey = "custom";
    } else {
      rangeMs = WINDOWS[windowKey] || 0;
      if (!rangeMs) throw new ApiError(422, "invalid_window", "window must be one of 1m, 5m, 15m, 1h, 24h, or 7d.");
      end = Date.now();
      start = end - rangeMs;
    }
    const limitRaw = Number(url.searchParams.get("limit") || (url.searchParams.get("downsample") === "true" ? 600 : 100));
    const limit = Number.isInteger(limitRaw) ? Math.max(1, Math.min(1200, limitRaw)) : 100;
    const after = parseCursor(url.searchParams.get("cursor"));
    const deviceId = process.env.CIEQ_DEVICE_ID || "cieq-pi-001";
    const db = await getDb();
    await ensureIndexes(db);
    const scope: Document = {
      room_id: roomId, device_id: deviceId, event_type: "telemetry", source: "physical",
      observed_at: { $gte: new Date(start).toISOString(), $lte: new Date(end).toISOString() },
    };
    let items: Document[];
    let hasMore = false;
    let bucketMs: number | null = null;
    if (url.searchParams.get("downsample") === "true") {
      bucketMs = Math.max(1000, Math.ceil(rangeMs / limit));
      const pipeline: Document[] = [
        { $match: scope },
        { $addFields: { _cieq_bucket: { $floor: { $divide: [{ $toLong: { $dateFromString: { dateString: "$observed_at" } } }, bucketMs] } } } },
      ];
      if (after) pipeline.push({ $match: { _cieq_bucket: { $lt: Math.floor(Date.parse(after.at) / bucketMs) } } });
      pipeline.push(
        { $sort: { observed_at: 1, event_id: 1 } },
        { $group: { _id: "$_cieq_bucket", item: { $last: "$$ROOT" } } },
        { $replaceRoot: { newRoot: "$item" } },
        { $sort: { observed_at: -1, event_id: -1 } },
        { $limit: limit + 1 },
      );
      items = await db.collection("events").aggregate<Document>(pipeline).toArray();
    } else {
      if (after) scope.$or = [
        { observed_at: { $lt: after.at, $gte: new Date(start).toISOString() } },
        { observed_at: after.at, event_id: { $lt: after.id } },
      ];
      items = await db.collection("events").find(scope)
        .sort({ observed_at: -1, event_id: -1 }).limit(limit + 1).toArray();
    }
    hasMore = items.length > limit;
    if (hasMore) items = items.slice(0, limit);
    const last = items.at(-1);
    const nextCursor = hasMore && last
      ? Buffer.from(JSON.stringify({ at: last.observed_at, id: last.event_id })).toString("base64url")
      : null;
    return apiResponse({
      room_id: roomId, device_id: deviceId, window: windowKey,
      items: items.map(publicTelemetry), has_more: hasMore, next_cursor: nextCursor,
      downsampled: url.searchParams.get("downsample") === "true", bucket_ms: bucketMs,
      from: new Date(start).toISOString(), to: new Date(end).toISOString(),
    }, 200, request);
  } catch (error) {
    return errorResponse(request, error);
  }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
