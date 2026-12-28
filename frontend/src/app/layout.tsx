import type { Metadata } from "next";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/fraunces/500.css";
import "@fontsource/fraunces/600.css";
import "@fontsource/fraunces/700.css";
import { Providers } from "@/components/Providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "TradeBridge — Calm Trading Desk",
  description:
    "Discover global demand, compare landed costs, verify FTA & CBAM advantages, and manage cross-border RFQs and procurement.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased selection:bg-[#0F766E]/15 selection:text-[#1F2933]">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
