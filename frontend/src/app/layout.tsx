import type { Metadata } from "next";
import type { ReactNode } from "react";

import "./globals.css";

export const metadata: Metadata = {
  title: "Clocked — Local Hardware Workbench",
  description:
    "Describe hardware in plain English. Generate spec, Verilog, firmware and testbench. Simulate in local Docker and debug failures.",
};

export default function RootLayout({
  children,
}: {
  children: ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
