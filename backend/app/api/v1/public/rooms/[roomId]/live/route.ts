import type { Document } from "mongodb";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { publicTelemetry as publicEvent } from "@/lib/public-telemetry";
import { ApiError, ensureIndexes, errorResponse, enforceRateLimit } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function validCursor(at: string | null, id: string | null, name: string) {
  if (at === null && id === null) return null;
  if (!at || !id || !Number.isFinite(Date.parse(at)) || id.length > 128) {
    throw new ApiError(422, "invalid_cursor", `${name} cursor requires a valid timestamp and ID.`);
  }
  return { at, id };
}

export async function GET(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const publicRoomId = process.env.CIEQ_PUBLIC_ROOM_ID || "room-001";
    if (roomId !== publicRoomId) throw new ApiError(404, "not_found", "Public classroom data is not enabled for this room.");
    const forwardedFor = request.headers.get("x-vercel-forwarded-for")
      || request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() || "unknown";
    enforceRateLimit(`public-live:${forwardedFor}`, 60);

    const url = new URL(request.url);
    const eventCursor = validCursor(url.searchParams.get("after_at"), url.searchParams.get("after_id"), "Event");
    const notificationCursor = validCursor(url.searchParams.get("notifications_after_at"), url.searchParams.get("notifications_after_id"), "Notification");
    const deviceId = process.env.CIEQ_DEVICE_ID || "cieq-pi-001";
    const db = await getDb();
    await ensureIndexes(db);
    const events = db.collection("events");
    const eventScope: Document = { room_id: roomId, device_id: deviceId, event_type: "telemetry", source: "physical" };
    const latestRaw = await events.find(eventScope).sort({ observed_at: -1, event_id: -1 }).limit(1).next();

    let samples: Document[] = [];
    let samplesHasMore = false;
    if (eventCursor) {
      const query: Document = { ...eventScope, $or: [
        { observed_at: { $gt: eventCursor.at } },
        { observed_at: eventCursor.at, event_id: { $gt: eventCursor.id } },
      ] };
      const page = await events.find(query).sort({ observed_at: 1, event_id: 1 }).limit(101).toArray();
      samplesHasMore = page.length > 100;
      samples = samplesHasMore ? page.slice(0, 100) : page;
    }

    const notificationsCollection = db.collection("notifications");
    const notificationScope = { room_id: roomId, device_id: deviceId, source: "physical" };
    let notificationItems: Document[];
    let notificationsHasMore = false;
    if (notificationCursor) {
      const page = await notificationsCollection.find({ ...notificationScope, $or: [
        { observed_at: { $gt: new Date(notificationCursor.at) } },
        { observed_at: new Date(notificationCursor.at), notification_id: { $gt: notificationCursor.id } },
      ] }).sort({ observed_at: 1, notification_id: 1 }).limit(101).toArray();
      notificationsHasMore = page.length > 100;
      notificationItems = notificationsHasMore ? page.slice(0, 100) : page;
    } else {
      notificationItems = (await notificationsCollection.find(notificationScope)
        .sort({ observed_at: -1, notification_id: -1 }).limit(50).toArray()).reverse();
    }

    const device = await db.collection("devices").findOne(
      { device_id: deviceId, room_id: roomId, revoked: { $ne: true } },
      { projection: { last_seen_at: 1 } },
    );
    const lastSeen = device?.last_seen_at ? new Date(device.last_seen_at) : null;
    const latest = latestRaw ? publicEvent(latestRaw) : null;
    const latestAt = latest?.observed_at ? Date.parse(latest.observed_at) : Number.NaN;
    return apiResponse({
      room_id: roomId,
      server_time: new Date().toISOString(),
      latest: latest ? { item: latest, stale: !Number.isFinite(latestAt) || Date.now() - latestAt > 90_000 } : null,
      samples: samples.map(publicEvent),
      samples_has_more: samplesHasMore,
      notifications: notificationItems.map((item) => ({
        notification_id: item.notification_id,
        event_id: item.event_id,
        code: item.code,
        status: item.status,
        severity: item.severity,
        message: item.message,
        observed_at: item.observed_at instanceof Date ? item.observed_at.toISOString() : item.observed_at,
      })),
      notifications_has_more: notificationsHasMore,
      device: {
        device_id: deviceId,
        online: lastSeen !== null && Number.isFinite(lastSeen.getTime()) && Date.now() - lastSeen.getTime() <= 90_000,
        last_contact_at: lastSeen && Number.isFinite(lastSeen.getTime()) ? lastSeen.toISOString() : null,
        actual_action: latest?.payload.actual_action ?? null,
        virtual_action: latest?.payload.virtual_action ?? null,
        virtual_windows_enabled: latest?.payload.virtual_windows_enabled ?? false,
        virtual_window_rule_available: latest?.payload.virtual_window_rule_available ?? null,
        virtual_action_semantics: latest?.payload.virtual_action_semantics ?? null,
        actual_window_states: latest?.payload.actual_window_states ?? null,
        servo_commanded_angles_deg: latest?.payload.servo_commanded_angles_deg ?? null,
        actuator_available: latest?.payload.actuator_available ?? null,
        physical_outputs_enabled: latest?.payload.physical_outputs_enabled ?? null,
        controller_running: latest?.payload.controller_running ?? null,
      },
    }, 200, request);
  } catch (error) {
    return errorResponse(request, error);
  }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
