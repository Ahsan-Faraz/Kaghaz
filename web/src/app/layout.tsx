import type { Metadata } from "next";
import { Cutive, Gulzar, Sometype_Mono } from "next/font/google";
import { connection } from "next/server";
import type { ReactNode } from "react";

import "./globals.css";

// Cutive: drawn after the faces of old IBM and Smith-Premier office typewriters.
const display = Cutive({ subsets: ["latin"], weight: "400", variable: "--font-cutive" });
const typed = Sometype_Mono({ subsets: ["latin"], variable: "--font-sometype" });
const urdu = Gulzar({ subsets: ["arabic"], weight: "400", variable: "--font-gulzar" });

export const metadata: Metadata = {
  title: { default: "Kaghaz: ask Pakistan's tax law", template: "%s | Kaghaz" },
  description:
    "Ask Pakistan's tax law in English, Urdu or Roman Urdu and see the page the answer comes from.",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  await connection(); // rendered per request: each response carries its own script nonce
  return (
    <html lang="en" className={`${display.variable} ${typed.variable} ${urdu.variable}`}>
      <body>{children}</body>
    </html>
  );
}
