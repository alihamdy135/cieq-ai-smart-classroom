import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, errorResponse, requireRoomUser } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(request: Request, context: { params: Promise<{ modelVersion: string }> }) {
  try {
    const user = await requireRoomUser(request, "__admin__", ["admin"]);
    const { modelVersion } = await context.params;
    const db = await getDb();
    const release = await db.collection("model_releases").findOne({ model_version: modelVersion, status: "staged", "manifest.deployable": true, "parity.passed": true });
    if (!release) throw new ApiError(404, "staged_model_not_found", "A parity-passing staged policy was not found.");
    await db.collection("model_releases").updateMany({ status: "approved" }, { $set: { status: "superseded", superseded_at: new Date() } });
    await db.collection("model_releases").updateOne({ _id: release._id, status: "staged" }, { $set: { status: "approved", approved_by: user.uid, approved_at: new Date() } });
    await db.collection("audit").insertOne({ action: "model.approved", model_version: modelVersion, actor_uid: user.uid, created_at: new Date() });
    return apiResponse({ model_version: modelVersion, status: "approved", physical_activation: "still_requires_local_validation" }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
