import { createHash } from "node:crypto";
import { MobileNoiseSampleSchema } from "@/lib/contracts";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, ensureIndexes, errorResponse, enforceRateLimit, parseOrThrow, readJson, requireRoomUser, stableFingerprint } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const user = await requireRoomUser(request, roomId);
    enforceRateLimit(`user:${user.uid}:mobile-noise`, 12);
    const sample = parseOrThrow(MobileNoiseSampleSchema, await readJson(request, 4 * 1024));
    const db = await getDb();
    await ensureIndexes(db);
    const document = {
      room_id: roomId,
      sample_id: sample.sample_id,
      sampled_at: new Date(sample.sampled_at),
      dbfs: sample.dbfs,
      source: sample.source,
      actor_hash: createHash("sha256").update(user.uid).digest("hex").slice(0, 24),
      received_at: new Date(),
    };
    const fingerprint = stableFingerprint({ room_id: roomId, ...sample });
    const existing = await db.collection("microphone_samples").findOne({ room_id: roomId, sample_id: sample.sample_id }, { projection: { payload_sha256: 1 } });
    if (existing) {
      if (existing.payload_sha256 !== fingerprint) throw new ApiError(409, "sample_id_conflict", "sample_id already exists with a different reading.");
      return apiResponse({ sample_id: sample.sample_id, status: "duplicate" }, 200, request);
    }
    try {
      await db.collection("microphone_samples").insertOne({ ...document, payload_sha256: fingerprint });
    } catch (error) {
      if (error && typeof error === "object" && "code" in error && error.code === 11000) {
        const raced = await db.collection("microphone_samples").findOne({ room_id: roomId, sample_id: sample.sample_id }, { projection: { payload_sha256: 1 } });
        if (raced?.payload_sha256 === fingerprint) return apiResponse({ sample_id: sample.sample_id, status: "duplicate" }, 200, request);
        throw new ApiError(409, "sample_id_conflict", "sample_id already exists with a different reading.");
      }
      throw error;
    }
    return apiResponse({ sample_id: sample.sample_id, status: "stored", source: "mobile_microphone", raw_audio_stored: false }, 201, request);
  } catch (error) {
    return errorResponse(request, error);
  }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
