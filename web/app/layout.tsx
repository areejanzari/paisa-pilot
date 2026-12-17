import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { Familjen_Grotesk, JetBrains_Mono } from "next/font/google";
import { ChatPanel } from "@/components/chat/ChatPanel";
import { ChatProvider } from "@/components/chat/ChatProvider";
import { Header } from "@/components/shell/Header";
import { apiGet } from "@/lib/api";
import type { Meta } from "@/lib/types";
import "./globals.css";

// Downloaded at build time and served by the app itself: the browser never asks Google.
const body = Familjen_Grotesk({ variable: "--f-body", subsets: ["latin", "latin-ext"] });
const num = JetBrains_Mono({
  variable: "--f-num",
  subsets: ["latin", "latin-ext"],
  weight: ["400", "500", "600"],
});

export const metadata: Metadata = {
  title: "Paisa Pilot",
  description: "Your money, day by day.",
  icons: {
    icon: [
      { url: "/favicon.ico", sizes: "48x48" },
      { url: "/favicon.svg", type: "image/svg+xml" },
    ],
    apple: "/apple-touch-icon.png",
  },
  manifest: "/site.webmanifest",
};

export const viewport: Viewport = { themeColor: "#141312" };

export default async function RootLayout({ children }: { children: ReactNode }) {
  // If /meta fails, the header still shows (logo and tabs) and so does the page.
  const meta = await apiGet<Meta>("/meta");
  return (
    <html lang="en" className={`${body.variable} ${num.variable}`}>
      <body>
        {/* The header's Ask box and the chat panel share the chat; the panel is mounted once. */}
        <ChatProvider>
          <Header meta={meta.ok ? meta.data : null} />
          <main className="wrap">{children}</main>
          <ChatPanel />
        </ChatProvider>
      </body>
    </html>
  );
}
