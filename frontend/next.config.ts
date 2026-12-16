import type { NextConfig } from "next";

// Where the Django backend runs. The app calls /api/v1/... on its own address and
// Next.js passes the call on to Django, so the browser never needs CORS.
const djangoUrl = process.env.DJANGO_API_URL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  // Django URLs end with a slash. Without this, Next.js would strip it and Django
  // would answer with a redirect.
  skipTrailingSlashRedirect: true,
  async rewrites() {
    return [
      { source: "/api/v1/:path*/", destination: `${djangoUrl}/api/v1/:path*/` },
      { source: "/api/v1/:path*", destination: `${djangoUrl}/api/v1/:path*` },
    ];
  },
};

export default nextConfig;
