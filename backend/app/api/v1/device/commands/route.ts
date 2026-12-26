import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { errorResponse, requireDevice } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  try {
    const device = await requireDevice(request);
    const url = new URL(request.url);
    const now = new Date();
    const rows = await (await getDb()).collection("commands").find({
      device_id: device.deviceId,
      status: { $in: ["pending", "delivered"] },
      public_proposal_only: { $ne: true },
      expires_at: { $gt: now },
      $or: [{ delivered_at: { $exists: false } }, { delivered_at: { $lt: new Date(now.getTime() - 60_000) } }],
    }).sort({ created_at: 1 }).limit(25).toArray();
    const commands = [];
    for (const row of rows) {
      const updated = await (await getDb()).collection("commands").findOneAndUpdate(
        { _id: row._id, status: { $in: ["pending", "delivered"] }, expires_at: { $gt: now } },
        { $set: { status: "delivered", delivered_at: now } },
        { returnDocument: "after", includeResultMetadata: false },
      );
      if (updated) commands.push({ command_id: updated.command_id, type: updated.type, action: updated.action, mode: updated.mode, expires_at: updated.expires_at, version: updated.version });
    }
    return apiResponse({ commands, server_time: now.toISOString() }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
