import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "CIEQ-AI API",
  description: "API for the CIEQ-AI smart classroom application",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}

