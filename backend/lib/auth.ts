import { createPublicKey, timingSafeEqual, verify } from "node:crypto";

type FirebaseClaims = {
  sub?: string;
  aud?: string;
  iss?: string;
  exp?: number;
  iat?: number;
  auth_time?: number;
  [key: string]: unknown;
};

type FirebaseHeader = { alg?: string; kid?: string };
type FirebaseUser = { uid: string };
type CertificateCache = { certs: Record<string, string>; expiresAt: number };

let certificateCache: CertificateCache | undefined;
const CERTIFICATE_URL =
  "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com";

async function getFirebaseCertificates(): Promise<Record<string, string>> {
  if (certificateCache && certificateCache.expiresAt > Date.now()) {
    return certificateCache.certs;
  }

  const response = await fetch(CERTIFICATE_URL, { cache: "no-store" });
  if (!response.ok) throw new Error("Unable to retrieve Firebase signing certificates.");
  const certs = (await response.json()) as Record<string, string>;
  const maxAge = response.headers.get("cache-control")?.match(/max-age=(\d+)/i)?.[1];
  const ttlMs = maxAge ? Number(maxAge) * 1000 : 60 * 60 * 1000;
  certificateCache = { certs, expiresAt: Date.now() + ttlMs };
  return certs;
}

function decodeJson<T>(segment: string): T {
  return JSON.parse(Buffer.from(segment, "base64url").toString("utf8")) as T;
}

async function verifyFirebaseIdToken(token: string, projectId: string): Promise<FirebaseUser | null> {
  const parts = token.split(".");
  if (parts.length !== 3 || token.length > 12_000) return null;

  const [encodedHeader, encodedClaims, encodedSignature] = parts;
  try {
    const header = decodeJson<FirebaseHeader>(encodedHeader);
    const claims = decodeJson<FirebaseClaims>(encodedClaims);
    if (header.alg !== "RS256" || !header.kid) return null;

    const now = Math.floor(Date.now() / 1000);
    if (
      claims.aud !== projectId ||
      claims.iss !== `https://securetoken.google.com/${projectId}` ||
      typeof claims.sub !== "string" ||
      claims.sub.length === 0 ||
      typeof claims.exp !== "number" ||
      typeof claims.iat !== "number" ||
      typeof claims.auth_time !== "number" ||
      claims.exp <= now ||
      claims.iat > now + 300 ||
      claims.auth_time > now + 300
    ) return null;

    const certs = await getFirebaseCertificates();
    const certificate = certs[header.kid];
    if (!certificate) return null;
    const valid = verify(
      "RSA-SHA256",
      Buffer.from(`${encodedHeader}.${encodedClaims}`),
      createPublicKey(certificate),
      Buffer.from(encodedSignature, "base64url"),
    );
    return valid ? { uid: claims.sub } : null;
  } catch {
    return null;
  }
}

export async function requireFirebaseUser(request: Request): Promise<FirebaseUser | null> {
  const token = request.headers.get("authorization")?.replace(/^Bearer\s+/i, "");
  const projectId = process.env.FIREBASE_PROJECT_ID;
  if (!token || !projectId) return null;
  return verifyFirebaseIdToken(token, projectId);
}

export function hasDeviceKey(request: Request) {
  const expected = process.env.DEVICE_API_KEY;
  const provided = request.headers.get("x-device-key");
  if (!expected || !provided) return false;
  const expectedBytes = Buffer.from(expected);
  const providedBytes = Buffer.from(provided);
  return expectedBytes.length === providedBytes.length && timingSafeEqual(expectedBytes, providedBytes);
}
