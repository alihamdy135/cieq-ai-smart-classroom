import { NextResponse } from "next/server";

export function apiResponse(data: unknown, status = 200, request?: Request) {
  const configured = process.env.APP_ORIGIN;
  const requestOrigin = request?.headers.get("origin");
  const allowed = configured && configured !== "*" ? configured : (requestOrigin || "*");
  return NextResponse.json(data, {
    status,
    headers: {
      "Access-Control-Allow-Origin": allowed,
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, Authorization, X-Device-Key",
      "Access-Control-Max-Age": "86400",
      "Cache-Control": "no-store",
    },
  });
}

export function optionsResponse() {
  return new Response(null, {
    status: 204,
    headers: {
      "Access-Control-Allow-Origin": process.env.APP_ORIGIN || "*",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, Authorization, X-Device-Key",
      "Access-Control-Max-Age": "86400",
    },
  });
}

