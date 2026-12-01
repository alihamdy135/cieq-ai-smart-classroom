import { ObjectId } from "mongodb";
import { z } from "zod";
import { hasDeviceKey } from "@/lib/auth";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";

export const runtime = "nodejs";

const AckSchema = z.object({ commandId: z.string().regex(/^[a-f\d]{24}$/i), status: z.enum(["applied", "failed"]), note: z.string().max(240).optional() });

export async function POST(request: Request) {
  if (!hasDeviceKey(request)) return apiResponse({ error: "Unauthorized device" }, 401, request);
  const parsed = AckSchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) return apiResponse({ error: "Invalid acknowledgement" }, 400, request);
  try {
    const db = await getDb();
    const result = await db.collection("commands").updateOne({ _id: new ObjectId(parsed.data.commandId) }, { $set: { status: parsed.data.status, acknowledgedAt: new Date(), note: parsed.data.note } });
    return apiResponse({ ok: result.modifiedCount === 1 }, 200, request);
  } catch (error) {
    return apiResponse({ error: error instanceof Error ? error.message : "Unable to acknowledge command" }, 503, request);
  }
}

export async function OPTIONS() { return optionsResponse(); }

