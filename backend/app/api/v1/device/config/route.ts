import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { errorResponse, requireDevice } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const defaultSettings = {
  temperature_c: 24, temperature_tolerance_c: 2,
  light_lux: 400, light_tolerance_lux: 100,
  gas_index_max: 65, noise_dbfs_max: -28, occupancy_grace_seconds: 300,
  occupancy_override: "auto",
};

export async function GET(request: Request) {
  try {
    const device = await requireDevice(request);
    const requestedVersion = Number(new URL(request.url).searchParams.get("version") || 0);
    const db = await getDb();
    const settings = await db.collection("settings").find({ room_id: device.roomId }).sort({ version: -1 }).limit(1).next();
    const config = settings?.payload || defaultSettings;
    const version = settings?.version || 0;
    const mode = await db.collection("device_state").findOne({ device_id: device.deviceId }, { projection: { mode: 1 } });
    const model = await db.collection("model_releases").find({ status: "approved" }).sort({ approved_at: -1 }).limit(1).next();
    return apiResponse({ device_id: device.deviceId, room_id: device.roomId, version, not_modified: requestedVersion === version, settings: config, mode: mode?.mode || "shadow", model_version: model?.model_version || null, server_time: new Date().toISOString() }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
