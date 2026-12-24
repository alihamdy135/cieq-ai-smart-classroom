import { randomUUID } from "node:crypto";
import { z } from "zod";
import { SettingsSchema } from "@/lib/contracts";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, errorResponse, parseOrThrow, readJson, requireRoomUser } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const defaults = { temperature_c: 24, temperature_tolerance_c: 2, humidity_pct: 50, humidity_tolerance_pct: 10, light_lux: 400, light_tolerance_lux: 100, gas_index_max: 65, noise_dbfs_max: -28 };
const UpdateSchema = z.object({ expected_version: z.number().int().nonnegative(), settings: SettingsSchema }).strict();

export async function GET(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    await requireRoomUser(request, roomId);
    const row = await (await getDb()).collection("settings").find({ room_id: roomId }).sort({ version: -1 }).limit(1).next();
    return apiResponse({ room_id: roomId, version: row?.version || 0, settings: row?.payload || defaults }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export async function PUT(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const user = await requireRoomUser(request, roomId);
    const body = parseOrThrow(UpdateSchema, await readJson(request, 16 * 1024));
    const db = await getDb();
    const current = await db.collection("settings").find({ room_id: roomId }).sort({ version: -1 }).limit(1).next();
    const currentVersion = current?.version || 0;
    if (currentVersion !== body.expected_version) throw new ApiError(409, "version_conflict", "Settings changed; reload before saving.");
    const version = currentVersion + 1;
    try {
      await db.collection("settings").insertOne({ room_id: roomId, version, payload: body.settings, updated_at: new Date(), updated_by: user.uid, request_id: randomUUID() });
    } catch (error) {
      if (error && typeof error === "object" && "code" in error && error.code === 11000) throw new ApiError(409, "version_conflict", "Settings changed; reload before saving.");
      throw error;
    }
    await db.collection("audit").insertOne({ room_id: roomId, actor_uid: user.uid, action: "settings.updated", version, created_at: new Date() });
    return apiResponse({ room_id: roomId, version, settings: body.settings }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
