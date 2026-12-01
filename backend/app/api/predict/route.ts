import { z } from "zod";
import { apiResponse, optionsResponse } from "@/lib/http";
import { classifyReading } from "@/lib/model";

export const runtime = "nodejs";

const ReadingSchema = z.object({
  temperatureC: z.number().min(-10).max(70),
  humidityPct: z.number().min(0).max(100),
  illuminanceLux: z.number().min(0).max(100000),
  noiseDbA: z.number().min(0).max(160),
  mq135AdcRaw: z.number().min(0).max(32767),
  occupied: z.boolean(),
});

export async function POST(request: Request) {
  const parsed = ReadingSchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) return apiResponse({ error: "Invalid model input", details: parsed.error.flatten() }, 400, request);
  return apiResponse({ ...classifyReading(parsed.data), modelVersion: "0.1.0-demo" }, 200, request);
}

export async function OPTIONS() { return optionsResponse(); }

