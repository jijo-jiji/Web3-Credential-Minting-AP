import type { NextConfig } from "next";

// Where the Django backend runs. The app calls /api/v1/... on its own address and
// Next.js passes the call on to Django, so the browser never needs CORS.
const djangoUrl = process.env.DJANGO_API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // Django URLs end with a slash. Without this, Next.js would strip it and Django
  // would answer with a redirect.
  skipTrailingSlashRedirect: true,
  experimental: {
    // REQ_F201: record import files go up to 20 MB, and they reach Django through the rewrite
    // below. Next.js cuts a request passed on this way at 10 MB unless told otherwise, which
    // broke bigger uploads. 21 MB leaves room for the form's own bytes around the file.
    proxyClientMaxBodySize: "21mb",
  },
  async rewrites() {
    return [
      { source: "/api/v1/:path*/", destination: `${djangoUrl}/api/v1/:path*/` },
      { source: "/api/v1/:path*", destination: `${djangoUrl}/api/v1/:path*` },
    ];
  },
};

export default nextConfig;
