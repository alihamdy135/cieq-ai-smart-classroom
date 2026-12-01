import { timingSafeEqual } from "node:crypto";
import { cert, getApps, initializeApp } from "firebase-admin/app";
import { getAuth } from "firebase-admin/auth";

function firebaseAdminAuth() {
  const json = process.env.FIREBASE_SERVICE_ACCOUNT;
  if (!json) throw new Error("FIREBASE_SERVICE_ACCOUNT is not configured.");
  const app = getApps()[0] ?? initializeApp({ credential: cert(JSON.parse(json)) });
  return getAuth(app);
}

export async function requireFirebaseUser(request: Request) {
  const token = request.headers.get("authorization")?.replace(/^Bearer\s+/i, "");
  if (!token) return null;
  try {
    return await firebaseAdminAuth().verifyIdToken(token);
  } catch {
    return null;
  }
}

export function hasDeviceKey(request: Request) {
  const expected = process.env.DEVICE_API_KEY;
  const provided = request.headers.get("x-device-key");
  if (!expected || !provided) return false;
  const expectedBytes = Buffer.from(expected);
  const providedBytes = Buffer.from(provided);
  return expectedBytes.length === providedBytes.length && timingSafeEqual(expectedBytes, providedBytes);
}

