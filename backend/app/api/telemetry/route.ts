import { z } from "zod";
import { hasDeviceKey } from "@/lib/auth";
import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const TelemetrySchema = z.object({
  roomId: z.string().min(1).max(64).default("classroom-01"),
  deviceId: z.string().min(1).max(64).default("pi3b-plus-01"),
  recordedAt: z.string().datetime().optional(),
  temperatureC: z.number().min(-10).max(70),
  humidityPct: z.number().min(0).max(100),
  illuminanceLux: z.number().min(0).max(100000),
  noiseDbA: z.number().min(0).max(160),
  mq135AdcRaw: z.number().min(0).max(32767),
  occupied: z.boolean(),
  movementDetected: z.boolean().optional(),
  qualityLabel: z.enum(["Good", "Moderate", "Poor"]).optional(),
  qualityConfidence: z.number().min(0).max(1).optional(),
  qualityProbabilities: z.object({ Good: z.number().min(0).max(1), Moderate: z.number().min(0).max(1), Poor: z.number().min(0).max(1) }).optional(),
  modelVersion: z.string().max(40).optional(),
  fanOn: z.boolean().optional(),
  warmLedOn: z.boolean().optional(),
  coolLedOn: z.boolean().optional(),
  buzzersActive: z.boolean().optional(),
  buzzerCorner: z.number().int().min(0).max(4).optional(),
});

export async function POST(request: Request) {
  if (!hasDeviceKey(request)) return apiResponse({ error: "Unauthorized device" }, 401, request);
  const parsed = TelemetrySchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) return apiResponse({ error: "Invalid telemetry payload", details: parsed.error.flatten() }, 400, request);
  try {
    const data = parsed.data;
    const document = { ...data, recordedAt: data.recordedAt ? new Date(data.recordedAt) : new Date(), receivedAt: new Date() };
    const db = await getDb();
    const result = await db.collection("telemetry").insertOne(document);
    return apiResponse({ ok: true, id: result.insertedId.toString(), recordedAt: document.recordedAt }, 201, request);
  } catch (error) {
    return apiResponse({ error: error instanceof Error ? error.message : "Unable to store telemetry" }, 503, request);
  }
}

export async function GET(request: Request) {
  const url = new URL(request.url);
  const roomId = (url.searchParams.get("roomId") || "classroom-01").slice(0, 64);
  const limit = Math.min(500, Math.max(1, Number(url.searchParams.get("limit") || 100)));
  const from = url.searchParams.get("from");
  const to = url.searchParams.get("to");
  const range: Record<string, Date> = {};
  if (from && Number.isFinite(Date.parse(from))) range.$gte = new Date(from);
  if (to && Number.isFinite(Date.parse(to))) range.$lte = new Date(to);
  try {
    const query: Record<string, unknown> = { roomId };
    if (Object.keys(range).length) query.recordedAt = range;
    const db = await getDb();
    const rows = await db.collection("telemetry").find(query).sort({ recordedAt: -1 }).limit(limit).toArray();
    return apiResponse({ items: rows.reverse().map((row) => ({ ...row, _id: row._id.toString() })) }, 200, request);
  } catch (error) {
    return apiResponse({ error: error instanceof Error ? error.message : "Unable to read telemetry" }, 503, request);
  }
}

export async function OPTIONS() { return optionsResponse(); }

