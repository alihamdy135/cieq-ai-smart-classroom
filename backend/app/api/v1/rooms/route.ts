import { apiResponse, optionsResponse } from "@/lib/http";
import { requireFirebaseUser } from "@/lib/auth";
import { getDb } from "@/lib/mongodb";
import { ApiError, ensureIndexes, errorResponse, enforceRateLimit } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  try {
    const user = await requireFirebaseUser(request);
    if (!user) throw new ApiError(401, "unauthenticated", "A valid Firebase ID token is required.");
    enforceRateLimit(`user:${user.uid}:rooms`, 60);
    const db = await getDb();
    await ensureIndexes(db);
    const record = await db.collection("users").findOne({ uid: user.uid, disabled: { $ne: true } }, { projection: { role: 1, room_ids: 1 } });
    if (!record || (record.role !== "teacher" && record.role !== "admin")) throw new ApiError(403, "forbidden", "The account has no classroom role.");
    const rooms = record.role === "admin"
      ? await db.collection("rooms").find({ disabled: { $ne: true } }, { projection: { room_id: 1 } }).limit(100).toArray()
      : (Array.isArray(record.room_ids) ? record.room_ids.filter((id): id is string => typeof id === "string") : []).map((room_id: string) => ({ room_id }));
    return apiResponse({ role: record.role, rooms: rooms.map((room) => room.room_id).filter((id): id is string => typeof id === "string").slice(0, 100) }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
