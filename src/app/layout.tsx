import type { Metadata } from "next";

import {
  CopilotChatConfigurationProvider,
  CopilotKitProvider,
} from "@copilotkit/react-core/v2";
import "./globals.css";
import "@copilotkit/react-core/v2/styles.css";
import { Montserrat, Playfair_Display } from "next/font/google";
import { cn } from "@/lib/utils";
import { brand } from "@/content/brand";

const playfairDisplayHeading = Playfair_Display({
  subsets: ["latin"],
  variable: "--font-heading",
});

const montserrat = Montserrat({
  subsets: ["latin"],
  variable: "--font-sans",
});

export const metadata: Metadata = {
  title: `${brand.product} | Deep Agents`,
  description:
    "Drug shortage detection and action planning with CopilotKit deep agents. Demo, not for clinical use.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={cn(
        "font-sans",
        montserrat.variable,
        playfairDisplayHeading.variable,
      )}
    >
      <body className="antialiased">
        <CopilotKitProvider
          runtimeUrl="/api/copilotkit"
          enableInspector={false}
        >
          <CopilotChatConfigurationProvider agentId="pharma_shortage_agent">
            {children}
          </CopilotChatConfigurationProvider>
        </CopilotKitProvider>
      </body>
    </html>
  );
}
