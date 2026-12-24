import { z } from "zod";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, errorResponse, parseOrThrow, readJson, requireDevice } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const AckSchema = z.object({
  status: z.enum(["applied", "rejected", "expired", "fault"]),
  actual_action: z.tuple([z.union([z.literal(0), z.literal(1), z.null()]), z.union([z.literal(0), z.literal(1), z.null()]), z.union([z.literal(0), z.literal(1), z.null()]), z.union([z.literal(0), z.literal(1), z.null()])]).optional(),
  actual_window_states: z.tuple([z.enum(["open", "closed", "moving", "unknown", "fault"]), z.enum(["open", "closed", "moving", "unknown", "fault"])]).optional(),
  actual_mode: z.enum(["shadow", "manual", "auto", "safe"]).optional(),
  note: z.string().max(240).optional(),
}).strict();

export async function POST(request: Request, context: { params: Promise<{ commandId: string }> }) {
  try {
    const device = await requireDevice(request);
    const { commandId } = await context.params;
    const body = parseOrThrow(AckSchema, await readJson(request));
    const db = await getDb();
    const command = await db.collection("commands").findOne({ command_id: commandId, device_id: device.deviceId, room_id: device.roomId });
    if (!command) throw new ApiError(404, "command_not_found", "Command was not found for this device.");
    if (body.status === "applied" && command.type === "manual_action" && !body.actual_action) throw new ApiError(422, "actual_state_required", "An applied manual action acknowledgement must include actual_action.");
    if (body.status === "applied" && command.type === "set_mode" && !body.actual_mode) throw new ApiError(422, "actual_mode_required", "An applied mode acknowledgement must include actual_mode.");
    if (command.status === body.status && command.acknowledged_at) return apiResponse({ ok: true, duplicate: true, status: command.status }, 200, request);
    if (new Date(command.expires_at).getTime() <= Date.now()) {
      await db.collection("commands").updateOne({ _id: command._id }, { $set: { status: "expired", acknowledged_at: new Date() } });
      throw new ApiError(409, "command_expired", "Expired commands cannot be applied.");
    }
    if (!["pending", "delivered"].includes(command.status)) throw new ApiError(409, "command_already_resolved", "Command has already been resolved.");
    const acknowledgedAt = new Date();
    const update = await db.collection("commands").updateOne({ _id: command._id, status: { $in: ["pending", "delivered"] } }, { $set: { status: body.status, actual_action: body.actual_action, actual_window_states: body.actual_window_states, actual_mode: body.actual_mode, note: body.note, acknowledged_at: acknowledgedAt } });
    if (update.modifiedCount !== 1) throw new ApiError(409, "command_already_resolved", "Command was resolved by another acknowledgement.");
    if (body.status === "applied" && command.type === "set_mode" && body.actual_mode) {
      await db.collection("device_state").updateOne({ device_id: device.deviceId }, { $set: { device_id: device.deviceId, room_id: device.roomId, mode: body.actual_mode, mode_updated_at: acknowledgedAt } }, { upsert: true });
    }
    if (body.status === "applied" && command.type === "manual_action") {
      await db.collection("device_state").updateOne({ device_id: device.deviceId }, { $set: { device_id: device.deviceId, room_id: device.roomId, actual_action: body.actual_action, actual_window_states: body.actual_window_states, state_updated_at: acknowledgedAt } }, { upsert: true });
    }
    await db.collection("devices").updateOne({ device_id: device.deviceId }, { $set: { last_ack_at: acknowledgedAt, last_command_status: body.status, actual_action: body.actual_action, actual_window_states: body.actual_window_states } });
    return apiResponse({ ok: true, duplicate: false, status: body.status, acknowledged_at: acknowledgedAt.toISOString() }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
