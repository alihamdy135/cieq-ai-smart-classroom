import { ObjectId } from "mongodb";
import { hasDeviceKey } from "@/lib/auth";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  if (!hasDeviceKey(request)) return apiResponse({ error: "Unauthorized device" }, 401, request);
  const url = new URL(request.url);
  const roomId = url.searchParams.get("roomId") || "classroom-01";
  try {
    const db = await getDb();
    const command = await db.collection("commands").findOneAndUpdate(
      { roomId, status: "pending" },
      { $set: { status: "delivered", deliveredAt: new Date() } },
      { sort: { createdAt: 1 }, returnDocument: "after", includeResultMetadata: false },
    );
    if (!command) return apiResponse({ command: null }, 200, request);
    return apiResponse({ command: { ...command, _id: (command._id as ObjectId).toString() } }, 200, request);
  } catch (error) {
    return apiResponse({ error: error instanceof Error ? error.message : "Unable to fetch commands" }, 503, request);
  }
}

export async function OPTIONS() { return optionsResponse(); }

