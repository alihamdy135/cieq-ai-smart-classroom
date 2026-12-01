import { apiResponse, optionsResponse } from "@/lib/http";
import metrics from "@/data/model_metrics.json";

export async function GET(request: Request) {
  return apiResponse(metrics, 200, request);
}

export async function OPTIONS() { return optionsResponse(); }

