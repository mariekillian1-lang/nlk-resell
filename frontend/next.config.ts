import type { NextConfig } from "next";

// Production : export statique servi par FastAPI (une seule origine, aucun secret côté navigateur).
// Développement : `npm run dev` relaie /api vers le backend local.
const dev = process.env.NODE_ENV === "development";
const config: NextConfig = {
  trailingSlash: true,
  images: { unoptimized: true },
  ...(dev
    ? { skipTrailingSlashRedirect: true,
        rewrites: async () => [{ source: "/api/:path*", destination: "http://localhost:8000/api/:path*" }] }
    : { output: "export" as const }),
};
export default config;
