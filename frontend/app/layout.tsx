import type { Metadata, Viewport } from "next";
import { Schibsted_Grotesk } from "next/font/google";
import type { ReactNode } from "react";
import { Shell } from "@/components/shell";
import "./globals.css";

const ui = Schibsted_Grotesk({ subsets: ["latin"], variable: "--font-ui" });
export const metadata: Metadata = { title: "NLK Resell AI", description: "Achat-revente avec validation humaine", robots: "noindex" };
export const viewport: Viewport = { themeColor: "#121314", viewportFit: "cover" };

export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="fr" className={ui.variable}><body><Shell>{children}</Shell></body></html>;
}
