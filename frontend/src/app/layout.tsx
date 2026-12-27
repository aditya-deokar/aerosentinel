import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import { Toaster } from "sonner";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "AeroSentinel — Autonomous Drone Security Analyst",
  description:
    "Cross-frame entity memory, deterministic evidence-backed alerting, hybrid frame search, and cited Q&A for docked security drones.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`dark ${inter.variable} ${jetbrainsMono.variable}`}
    >
      <body className="min-h-screen bg-[#09090b] font-sans text-zinc-100 antialiased selection:bg-zinc-200 selection:text-zinc-950">
        {children}
        <Toaster
          theme="dark"
          position="bottom-left"
          duration={4500}
          style={{ zIndex: 100 }}
          toastOptions={{
            className:
              "border border-white/10 bg-[#14151a] text-zinc-100 shadow-2xl",
          }}
        />
      </body>
    </html>
  );
}
