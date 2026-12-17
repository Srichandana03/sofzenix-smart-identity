import type { Metadata, Viewport } from "next";
import { Inter, Manrope, Poppins } from "next/font/google";

import { AuthProvider } from "@/components/app/auth-provider";
import { Toaster } from "@/components/ui/sonner";

import { COMMERCE_ENABLED } from "@/lib/features";
import { SITE_URL } from "@/lib/site";

import "./globals.css";

const inter = Inter({ variable: "--font-inter", subsets: ["latin"], display: "swap" });
const poppins = Poppins({ variable: "--font-poppins", subsets: ["latin"], weight: ["400", "500", "600", "700"], display: "swap" });

// Public website typeface (bold modern sans-serif, weights 400-800). next/font serves the files from this site.
const manrope = Manrope({ variable: "--font-manrope", subsets: ["latin"], display: "swap" });

export const metadata: Metadata = {
  title: { default: "Sofzenix Smart Digital Identity", template: "%s · Sofzenix" },
  description:
    COMMERCE_ENABLED
      ? "Digital visiting cards, resume cards and print-ready PVC identity cards with secure QR codes — for professionals and companies."
      : "Visiting cards with a digital profile and a permanent QR code, prepared by Sofzenix IT Solutions.",
  applicationName: "Sofzenix Smart Digital Identity",
  metadataBase: new URL(SITE_URL),
  openGraph: { siteName: "Sofzenix", type: "website", locale: "en_IN" },
};

export const viewport: Viewport = { themeColor: "#111827", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${inter.variable} ${poppins.variable} ${manrope.variable} site-scroll h-full antialiased`}>
      <body className="min-h-full flex flex-col">
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[100] focus:rounded-md focus:bg-white focus:px-3 focus:py-2 focus:shadow">
          Skip to content
        </a>
        <AuthProvider>{children}</AuthProvider>
        <Toaster richColors position="top-right" />
      </body>
    </html>
  );
}
