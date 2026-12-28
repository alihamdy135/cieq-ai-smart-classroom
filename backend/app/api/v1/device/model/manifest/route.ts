import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { errorResponse, requireDevice } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  try {
    const device = await requireDevice(request);
    const release = await (await getDb()).collection("model_releases").find({ status: "approved" }).sort({ approved_at: -1 }).limit(1).next();
    if (!release) return apiResponse({ model: null, device_id: device.deviceId, reason: "no_approved_model" }, 200, request);
    return apiResponse({ model: release.manifest, artifact_uri: release.artifact_uri, artifact_sha256: release.artifact_sha256, model_version: release.model_version, approved_at: release.approved_at }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
