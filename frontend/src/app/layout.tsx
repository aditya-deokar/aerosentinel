import type { Metadata } from "next";
import { Toaster } from "sonner";
import "./globals.css";

export const metadata: Metadata = {
  title: "AeroSentinel — Drone Security Analyst Agent",
  description:
    "Agentic AI drone security monitoring, cross-frame memory, evidence-backed alerting, hybrid frame indexing, and cited Q&A.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#070b14] text-slate-200 antialiased">
        {children}
        <Toaster
          theme="dark"
          position="bottom-right"
          richColors
          toastOptions={{
            className: "border border-slate-700/80 bg-slate-900 text-slate-100",
          }}
        />
      </body>
    </html>
  );
}
