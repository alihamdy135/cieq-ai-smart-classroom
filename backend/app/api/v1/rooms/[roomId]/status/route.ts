import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { errorResponse, requireRoomUser } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    await requireRoomUser(request, roomId);
    const db = await getDb();
    const device = await db.collection("devices").findOne({ room_id: roomId, revoked: { $ne: true } }, { projection: { device_id: 1, last_seen_at: 1, last_ack_at: 1, pending_event_count: 1, mode: 1, health: 1 } });
    const state = device ? await db.collection("device_state").findOne({ device_id: device.device_id }, { projection: { mode: 1, actual_action: 1, actual_window_states: 1 } }) : null;
    const pendingCommands = device ? await db.collection("commands").countDocuments({ device_id: device.device_id, status: { $in: ["pending", "delivered"] }, public_proposal_only: { $ne: true }, expires_at: { $gt: new Date() } }) : 0;
    const lastSeen = device?.last_seen_at ? new Date(device.last_seen_at) : null;
    return apiResponse({
      device_id: device?.device_id || null,
      online: lastSeen !== null && Date.now() - lastSeen.getTime() <= 90_000,
      last_contact_at: lastSeen?.toISOString() || null,
      last_ack_at: device?.last_ack_at ? new Date(device.last_ack_at).toISOString() : null,
      queued_records: typeof device?.pending_event_count === "number" && Number.isInteger(device.pending_event_count)
        ? device.pending_event_count
        : null,
      pending_commands: pendingCommands,
      mode: state?.mode || device?.mode || "shadow",
      actual_action: state?.actual_action || null,
      actual_window_states: state?.actual_window_states || null,
      health: device?.health || null,
      source: device ? "device_heartbeat" : "none",
    }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
