import { createHash } from "node:crypto";
import { TeacherMessageSchema } from "@/lib/contracts";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, errorResponse, enforceRateLimit, ensureIndexes, parseOrThrow, readJson, requireRoomUser, stableFingerprint } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const user = await requireRoomUser(request, roomId, ["teacher", "admin"]);
    enforceRateLimit(`user:${user.uid}:messages-read`, 120);
    const url = new URL(request.url);
    const rawLimit = Number(url.searchParams.get("limit") || 50);
    const limit = Number.isInteger(rawLimit) ? Math.min(100, Math.max(1, rawLimit)) : 50;
    const db = await getDb();
    await ensureIndexes(db);
    const items = await db.collection("teacher_messages")
      .find({ room_id: roomId }, { projection: { _id: 0, message_id: 1, kind: 1, text: 1, teacher_pseudonym: 1, submitted_at: 1 } })
      .sort({ submitted_at: -1, message_id: -1 }).limit(limit).toArray();
    return apiResponse({ room_id: roomId, items, limit }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export async function POST(request: Request, context: { params: Promise<{ roomId: string }> }) {
  try {
    const { roomId } = await context.params;
    const user = await requireRoomUser(request, roomId, ["teacher", "admin"]);
    enforceRateLimit(`user:${user.uid}:messages-write`, 20);
    const body = parseOrThrow(TeacherMessageSchema, await readJson(request, 8 * 1024));
    const teacherPseudonym = createHash("sha256")
      .update(`${user.uid}:${process.env.MESSAGE_PSEUDONYM_SALT || "local-only"}`)
      .digest("hex").slice(0, 24);
    const document = {
      ...body,
      room_id: roomId,
      teacher_pseudonym: teacherPseudonym,
      submitted_at: new Date(),
      payload_sha256: stableFingerprint(body),
    };
    const db = await getDb();
    await ensureIndexes(db);
    try { await db.collection("teacher_messages").insertOne(document); }
    catch (error) {
      if (error && typeof error === "object" && "code" in error && error.code === 11000) {
        const prior = await db.collection("teacher_messages").findOne(
          { room_id: roomId, message_id: body.message_id },
          { projection: { payload_sha256: 1 } },
        );
        if (prior?.payload_sha256 === document.payload_sha256) {
          return apiResponse({ ok: true, duplicate: true, message_id: body.message_id }, 200, request);
        }
        throw new ApiError(409, "message_id_conflict", "message_id already exists with different content.");
      }
      throw error;
    }
    return apiResponse({ ok: true, duplicate: false, message_id: body.message_id }, 201, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
