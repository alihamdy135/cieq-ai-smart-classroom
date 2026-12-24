import { createHmac } from "node:crypto";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, errorResponse, parseDate, requireRoomUser } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  try {
    await requireRoomUser(request, "__admin__", ["admin"]);
    const salt = process.env.EXPORT_PSEUDONYM_SALT;
    if (!salt || salt.length < 32) throw new ApiError(503, "export_not_configured", "An export pseudonym salt must be configured.");
    const url = new URL(request.url);
    const from = parseDate(url.searchParams.get("from"), "from");
    const to = parseDate(url.searchParams.get("to"), "to");
    const limitRaw = Number(url.searchParams.get("limit") || 500);
    const limit = Number.isFinite(limitRaw) ? Math.max(1, Math.min(1000, Math.floor(limitRaw))) : 500;
    const query: Record<string, unknown> = { event_type: "telemetry", source: "physical" };
    if (from || to) query.observed_at = { ...(from ? { $gte: from.toISOString() } : {}), ...(to ? { $lte: to.toISOString() } : {}) };
    const events = await (await getDb()).collection("events").find(query, { projection: { event_id: 1, room_id: 1, device_id: 1, session_id: 1, observed_at: 1, payload: 1 } }).sort({ observed_at: 1, event_id: 1 }).limit(limit).toArray();
    const rows = events.map((event) => ({
      event_id: event.event_id,
      room_pseudonym: createHmac("sha256", salt).update(String(event.room_id)).digest("hex").slice(0, 24),
      device_pseudonym: createHmac("sha256", salt).update(String(event.device_id)).digest("hex").slice(0, 24),
      session_pseudonym: createHmac("sha256", salt).update(String(event.session_id)).digest("hex").slice(0, 24),
      observed_at: event.observed_at,
      observation: event.payload?.observation,
      score_pct: event.payload?.score_pct ?? null,
      score_coverage_pct: event.payload?.score_coverage_pct ?? 0,
      source: "physical",
    }));
    return apiResponse({ export_version: "1.0", generated_at: new Date().toISOString(), count: rows.length, limit, rows }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
