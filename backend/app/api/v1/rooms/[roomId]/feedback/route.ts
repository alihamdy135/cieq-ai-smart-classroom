import { createHash } from "node:crypto";
import { FeedbackSchema } from "@/lib/contracts";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, errorResponse, enforceRateLimit, parseOrThrow, readJson, requireRoomUser, stableFingerprint } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const user = await requireRoomUser(request, roomId, ["teacher", "admin"]);
    enforceRateLimit(`user:${user.uid}:feedback`, 30);
    const body = parseOrThrow(FeedbackSchema, await readJson(request, 16 * 1024));
    const db = await getDb();
    const event = await db.collection("events").findOne({ room_id: roomId, event_id: body.event_id, event_type: "telemetry" }, { projection: { event_id: 1, observed_at: 1, payload: 1 } });
    if (!event) throw new ApiError(404, "event_not_found", "Feedback must refer to a telemetry event in this room.");
    const teacherKey = createHash("sha256").update(`${user.uid}:${process.env.FEEDBACK_PSEUDONYM_SALT || "local-only"}`).digest("hex").slice(0, 24);
    const document = { ...body, room_id: roomId, teacher_pseudonym: teacherKey, context: event.payload.observation, received_at: new Date(), payload_sha256: stableFingerprint(body) };
    try { await db.collection("feedback").insertOne(document); }
    catch (error) {
      if (error && typeof error === "object" && "code" in error && error.code === 11000) {
        const prior = await db.collection("feedback").findOne({ room_id: roomId, feedback_id: body.feedback_id }, { projection: { payload_sha256: 1 } });
        if (prior?.payload_sha256 === document.payload_sha256) return apiResponse({ ok: true, duplicate: true, feedback_id: body.feedback_id }, 200, request);
        throw new ApiError(409, "feedback_id_conflict", "feedback_id already exists with a different payload.");
      }
      throw error;
    }
    return apiResponse({ ok: true, duplicate: false, feedback_id: body.feedback_id }, 201, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
