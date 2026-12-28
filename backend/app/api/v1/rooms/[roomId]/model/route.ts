import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { errorResponse, requireRoomUser } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    await requireRoomUser(request, (await context.params).roomId);
    const release = await (await getDb()).collection("model_releases").find({ status: "approved" }).sort({ approved_at: -1 }).limit(1).next();
    if (!release) return apiResponse({ model: null, status: "no_approved_model" }, 200, request);
    return apiResponse({ model: { model_version: release.model_version, status: release.status, approved_at: release.approved_at, manifest: release.manifest, evaluation: release.parity, activation_note: "Approval does not bypass Pi checksum, golden-vector, hardware, or shadow checks." } }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
