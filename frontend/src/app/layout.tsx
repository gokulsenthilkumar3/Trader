import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "TradeBridge — Global Trade & Financial Intelligence",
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
      <body className="min-h-screen bg-[#F4F5F3] text-[#263746] antialiased selection:bg-[#37688A]/15 selection:text-[#263746]">
        {children}
      </body>
    </html>
  );
}
