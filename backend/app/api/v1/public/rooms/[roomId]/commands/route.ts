import { CommandSchema } from "@/lib/contracts";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import {
  ApiError,
  ensureIndexes,
  errorResponse,
  enforceRateLimit,
  parseOrThrow,
  readJson,
  stableFingerprint,
} from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

/**
 * The public app can submit only short-lived, room-001 manual/safe/shadow
 * requests. Pi-side local arming and all hardware interlocks remain mandatory.
 */
export async function POST(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const publicRoomId = process.env.CIEQ_PUBLIC_ROOM_ID || "room-001";
    if (roomId !== publicRoomId) throw new ApiError(404, "not_found", "Public classroom control is not enabled for this room.");

    const forwardedFor = request.headers.get("x-vercel-forwarded-for")
      || request.headers.get("x-forwarded-for")?.split(",")[0]?.trim()
      || "unknown";
    enforceRateLimit(`public-command:${roomId}:${forwardedFor}`, 10);

    const command = parseOrThrow(CommandSchema, await readJson(request, 16 * 1024));
    if (command.type === "set_mode" && command.mode === "auto") {
      throw new ApiError(403, "automatic_mode_locked", "Automatic mode cannot be requested from the public classroom app.");
    }
    const expiry = Date.parse(command.expires_at);
    if (!Number.isFinite(expiry) || expiry <= Date.now() || expiry > Date.now() + 125_000) {
      throw new ApiError(422, "invalid_expiry", "Public commands must expire within two minutes.");
    }

    const db = await getDb();
    await ensureIndexes(db);
    const device = await db.collection("devices").findOne(
      { room_id: roomId, revoked: { $ne: true } },
      { projection: { device_id: 1, last_seen_at: 1 } },
    );
    if (!device || typeof device.device_id !== "string") {
      throw new ApiError(409, "device_unavailable", "No active Raspberry Pi is assigned to this room.");
    }
    const lastSeen = device.last_seen_at ? new Date(device.last_seen_at).getTime() : Number.NaN;
    if (!Number.isFinite(lastSeen) || Date.now() - lastSeen > 90_000) {
      throw new ApiError(409, "device_offline", "The Raspberry Pi is offline. Reconnect it before sending a control request.");
    }

    const payloadHash = stableFingerprint(command);
    const document = {
      ...command,
      room_id: roomId,
      device_id: device.device_id,
      expires_at: new Date(expiry),
      status: "pending",
      created_at: new Date(),
      requested_by: "public-room-001",
      payload_sha256: payloadHash,
    };
    try {
      await db.collection("commands").insertOne(document);
    } catch (error) {
      if (error && typeof error === "object" && "code" in error && error.code === 11000) {
        const prior = await db.collection("commands").findOne(
          { command_id: command.command_id },
          { projection: { payload_sha256: 1, status: 1 } },
        );
        if (prior?.payload_sha256 === payloadHash) {
          return apiResponse({ command_id: command.command_id, status: prior.status, duplicate: true }, 200, request);
        }
        throw new ApiError(409, "command_id_conflict", "command_id already exists with a different payload.");
      }
      throw error;
    }

    await db.collection("audit").insertOne({
      room_id: roomId,
      action: "public_command.created",
      command_id: command.command_id,
      actor: "public-room-001",
      created_at: new Date(),
    });
    return apiResponse({ command_id: command.command_id, status: "pending", expires_at: command.expires_at, duplicate: false }, 202, request);
  } catch (error) {
    return errorResponse(request, error);
  }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
