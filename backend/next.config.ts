import type { NextConfig } from "next";
import path from "node:path";
import { fileURLToPath } from "node:url";

const backendRoot = path.dirname(fileURLToPath(import.meta.url));
const repositoryRoot = path.resolve(backendRoot, "..");

const nextConfig: NextConfig = {
  poweredByHeader: false,
  // The API imports its single-source JSON contracts from the repository root.
  turbopack: { root: repositoryRoot },
  outputFileTracingRoot: repositoryRoot,
};

export default nextConfig;

