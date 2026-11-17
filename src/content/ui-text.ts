import { brand } from "@/content/brand";

export const welcomeTitle = "Ask about a drug shortage.";

export const chatTitle = `${brand.product} AI`;

export const assistantInstructions = `You are the ${brand.product} AI assistant. Demo, not for clinical use. Answer only from tool results; never state a figure of your own.`;

export const navItems = [{ name: "Signals", href: "/" }] as const;

export const signalsPanelText = {
  title: "Signals",
  subtitle: "Drug shortage signals",
  empty: "No signal yet.",
} as const;

// The receipt that stays in the thread once an approval card is answered.
export const approvalReceiptText = {
  rejected: "Rejected",
  approved: "Approved by you",
} as const;

export const approvalCardText = {
  title: "Approval needed",
  approve: "Approve",
  reject: "Reject",
} as const;

export const figureCheckText = {
  checking: "Checking figures…",
  unverified: "unverified",
} as const;
