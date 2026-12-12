import type { NextConfig } from "next";

// Static export: the backend (FastAPI) serves the built files from frontend/out
// on the same port, so end users only run one process.
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
};

export default nextConfig;
