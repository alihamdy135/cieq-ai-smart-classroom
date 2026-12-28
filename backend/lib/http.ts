import { NextResponse } from "next/server";

export function apiResponse(data: unknown, status = 200, request?: Request) {
  const configured = process.env.APP_ORIGINS || process.env.APP_ORIGIN || "";
  const origins = configured.split(",").map((origin) => origin.trim()).filter(Boolean);
  const requestOrigin = request?.headers.get("origin");
  const allowed = requestOrigin && origins.includes(requestOrigin) ? requestOrigin : undefined;
  const headers: Record<string, string> = {
    "Access-Control-Allow-Methods": "GET, POST, PUT, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    "Access-Control-Max-Age": "600",
    "Cache-Control": "no-store",
    "Vary": "Origin",
  };
  if (allowed) headers["Access-Control-Allow-Origin"] = allowed;
  return NextResponse.json(data, {
    status,
    headers,
  });
}

export function optionsResponse(request?: Request) {
  const configured = process.env.APP_ORIGINS || process.env.APP_ORIGIN || "";
  const origins = configured.split(",").map((origin) => origin.trim()).filter(Boolean);
  const requestOrigin = request?.headers.get("origin");
  const headers = new Headers({
    "Access-Control-Allow-Methods": "GET, POST, PUT, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, Authorization",
    "Access-Control-Max-Age": "600",
    "Vary": "Origin",
  });
  if (requestOrigin && origins.includes(requestOrigin)) headers.set("Access-Control-Allow-Origin", requestOrigin);
  else if (!requestOrigin && origins.length === 1) headers.set("Access-Control-Allow-Origin", origins[0]);
  return new Response(null, { status: 204, headers });
}

