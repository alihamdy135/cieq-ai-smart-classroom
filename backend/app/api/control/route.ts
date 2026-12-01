import { z } from "zod";
import { requireFirebaseUser } from "@/lib/auth";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";

export const runtime = "nodejs";

const CommandSchema = z.object({
  roomId: z.string().min(1).max(64).default("classroom-01"),
  fanPercent: z.number().int().min(0).max(100),
  warmLedPercent: z.number().int().min(0).max(100),
  coolLedPercent: z.number().int().min(0).max(100),
  muteBuzzers: z.boolean(),
});

export async function POST(request: Request) {
  const user = await requireFirebaseUser(request);
  if (!user) return apiResponse({ error: "Sign in to send control commands" }, 401, request);
  const parsed = CommandSchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) return apiResponse({ error: "Invalid command", details: parsed.error.flatten() }, 400, request);
  try {
    const db = await getDb();
    const createdAt = new Date();
    const result = await db.collection("commands").insertOne({ ...parsed.data, createdAt, requestedBy: user.uid, status: "pending" });
    return apiResponse({ ok: true, commandId: result.insertedId.toString(), createdAt }, 201, request);
  } catch (error) {
    return apiResponse({ error: error instanceof Error ? error.message : "Unable to queue command" }, 503, request);
  }
}

export async function OPTIONS() { return optionsResponse(); }

