import { createHash } from "node:crypto";
import { CommandSchema } from "@/lib/contracts";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, errorResponse, enforceRateLimit, parseOrThrow, readJson, requireRoomUser, stableFingerprint } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const user = await requireRoomUser(request, roomId);
    enforceRateLimit(`user:${user.uid}:command`, 30);
    const command = parseOrThrow(CommandSchema, await readJson(request, 16 * 1024));
    const expiry = Date.parse(command.expires_at);
    if (!Number.isFinite(expiry) || expiry <= Date.now() || expiry > Date.now() + 30 * 60_000) throw new ApiError(422, "invalid_expiry", "Command expiry must be within the next 30 minutes.");
    if (command.type === "set_mode" && command.mode === "auto" && user.role !== "admin") throw new ApiError(403, "admin_required", "Only an admin may request auto mode.");
    const db = await getDb();
    if (command.type === "set_mode" && command.mode === "auto") {
      const release = await db.collection("model_releases").findOne({ status: "approved", "manifest.deployable": true }, { projection: { model_version: 1 } });
      if (!release) throw new ApiError(409, "model_not_approved", "Auto mode requires an approved deployable model manifest.");
    }
    const device = await db.collection("devices").findOne({ room_id: roomId, revoked: { $ne: true } }, { projection: { device_id: 1 } });
    if (!device) throw new ApiError(409, "device_unavailable", "No active edge device is assigned to this room.");
    const document = { ...command, room_id: roomId, device_id: device.device_id, expires_at: new Date(expiry), status: "pending", created_at: new Date(), requested_by: createHash("sha256").update(user.uid).digest("hex").slice(0, 24), payload_sha256: stableFingerprint(command) };
    try { await db.collection("commands").insertOne(document); }
    catch (error) {
      if (error && typeof error === "object" && "code" in error && error.code === 11000) {
        const prior = await db.collection("commands").findOne({ command_id: command.command_id }, { projection: { payload_sha256: 1, status: 1 } });
        if (prior?.payload_sha256 === document.payload_sha256) return apiResponse({ command_id: command.command_id, status: prior.status, duplicate: true }, 200, request);
        throw new ApiError(409, "command_id_conflict", "command_id already exists with a different payload.");
      }
      throw error;
    }
    await db.collection("audit").insertOne({ room_id: roomId, action: "command.created", command_id: command.command_id, actor_hash: document.requested_by, created_at: new Date() });
    return apiResponse({ command_id: command.command_id, status: "pending", expires_at: command.expires_at, duplicate: false }, 202, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
