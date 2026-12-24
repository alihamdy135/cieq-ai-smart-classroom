import { z } from "zod";
import { PolicyManifestSchema } from "@/lib/contracts";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, errorResponse, parseOrThrow, readJson, requireRoomUser } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const StageSchema = z.object({
  model_version: z.string().min(1).max(128),
  artifact_sha256: z.string().regex(/^[a-f\d]{64}$/i),
  storage_key: z.string().regex(/^models\/[a-zA-Z0-9._/-]{1,240}$/),
  manifest: PolicyManifestSchema,
  parity: z.object({ passed: z.literal(true), vectors_checked: z.number().int().min(1000), max_absolute_error: z.number().finite().min(0).max(0.00001) }).strict(),
}).strict();

export async function GET(request: Request) {
  try {
    await requireRoomUser(request, "__admin__", ["admin"]);
    const releases = await (await getDb()).collection("model_releases")
      .find({ status: { $in: ["staged", "approved"] } }, { projection: { model_version: 1, status: 1, manifest: 1, parity: 1, staged_at: 1, approved_at: 1 } })
      .sort({ staged_at: -1 }).limit(20).toArray();
    return apiResponse({ releases }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export async function POST(request: Request) {
  try {
    const user = await requireRoomUser(request, "__admin__", ["admin"]);
    const body = parseOrThrow(StageSchema, await readJson(request, 128 * 1024));
    if (!body.manifest.deployable || body.manifest.model_version !== body.model_version || body.manifest.sha256 !== body.artifact_sha256) throw new ApiError(422, "model_manifest_mismatch", "Artifact, manifest, or deployable status does not match.");
    const db = await getDb();
    const existing = await db.collection("model_releases").findOne({ model_version: body.model_version });
    if (existing) throw new ApiError(409, "model_version_exists", "That model version is already registered.");
    await db.collection("model_releases").insertOne({ model_version: body.model_version, artifact_sha256: body.artifact_sha256, artifact_uri: body.storage_key, manifest: body.manifest, parity: body.parity, status: "staged", staged_by: user.uid, staged_at: new Date() });
    await db.collection("audit").insertOne({ action: "model.staged", model_version: body.model_version, actor_uid: user.uid, created_at: new Date() });
    return apiResponse({ model_version: body.model_version, status: "staged", requires_admin_approval: true }, 201, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
