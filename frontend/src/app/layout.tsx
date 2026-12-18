import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TradeBridge — Global Trade Intelligence & Buyer–Seller Platform",
  description:
    "Discover global demand, compare landed costs, verify 2026 FTA & CBAM advantages, and match verified buyers and suppliers.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen antialiased selection:bg-sky-500/30 selection:text-sky-200">
        {children}
      </body>
    </html>
  );
}
