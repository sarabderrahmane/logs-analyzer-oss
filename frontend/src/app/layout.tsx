import type { Metadata } from "next";
import { IBM_Plex_Sans, IBM_Plex_Mono } from "next/font/google";

import "./globals.css";
import { Providers } from "./providers";

// Refonte Logs Analyzer (design Claude Design) — bascule vers IBM Plex.
// Les variables CSS conservent leurs noms historiques (--font-inter,
// --font-jetbrains) pour rester compatibles avec les fallbacks déjà
// référencés dans globals.css sans toucher tout l'arbre.
const plexSans = IBM_Plex_Sans({
  subsets: ["latin"],
  display: "swap",
  weight: ["400", "500", "600", "700"],
  variable: "--font-inter",
});

const plexMono = IBM_Plex_Mono({
  subsets: ["latin"],
  display: "swap",
  weight: ["400", "500", "600"],
  variable: "--font-jetbrains",
});

export const metadata: Metadata = {
  title: "Logs Analyzer · Dashboard",
  description:
    "Identification Googlebot + bots IA, analyse du budget crawl, détection des orphelines.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="fr"
      className={`${plexSans.variable} ${plexMono.variable}`}
      suppressHydrationWarning
    >
      {/* suppressHydrationWarning sur body : neutralise le diff cause par
          les extensions navigateur (ColorZilla `cz-shortcut-listen`, Grammarly,
          etc.) qui injectent des attributs avant l'hydration. Sans ca React
          abandonne le patch up de l'arbre entier et les boundaries Suspense
          en streaming ne sont jamais swappees -> stuck-skeleton sur ~10
          pages. */}
      <body suppressHydrationWarning>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
