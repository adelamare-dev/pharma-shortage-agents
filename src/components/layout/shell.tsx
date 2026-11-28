"use client";

import {
  CopilotChatAssistantMessage,
  CopilotChatInput,
  CopilotSidebar,
  CopilotSidebarView,
  useAgentContext,
  useAgent,
  useRenderTool,
  ToolCallStatus,
} from "@copilotkit/react-core/v2";
import { useEffect, useState } from "react";
import type React from "react";
import { ToolCard } from "@/components/chat/tool-card";
import { RunErrorBanner } from "@/components/chat/run-error-banner";
import { VerifiedMarkdown } from "@/components/chat/verified-markdown";
import { cn } from "@/lib/utils";
import { TIMELINE_STEP_EVENT } from "@/lib/subagent-steps";
import { focusLatestPlanCard, usePlanReviewRequest } from "@/lib/cross-links";
import { recordTimelineInput } from "@/lib/run-timeline";
import { parseTimelineStep } from "@/lib/timeline-reducer";
import { useRequestApproval } from "@/hooks/use-request-approval";
import { Sidebar } from "./sidebar";
import {
  assistantInstructions,
  chatTitle,
  welcomeTitle,
} from "@/content/ui-text";

// Custom assistant message: only shows the toolbar (copy button) for the
// latest assistant turn, and reveals it on hover instead of leaving it
// pinned in the middle of the conversation.
function HoverToolbarAssistantMessage(
  props: React.ComponentProps<typeof CopilotChatAssistantMessage>,
) {
  const { messages, message, className } = props;
  const isLatest =
    messages !== undefined &&
    messages[messages.length - 1]?.id === message.id;
  return (
    <CopilotChatAssistantMessage
      {...props}
      markdownRenderer={VerifiedMarkdown}
      toolbarVisible={isLatest}
      className={cn(className, "group")}
      toolbar='opacity-0 group-hover:opacity-100 transition-opacity'
    />
  );
}

// The chat input with the failure notice of the last run above it.
function InputWithRunError(
  props: React.ComponentProps<typeof CopilotChatInput>,
) {
  return (
    <div>
      <RunErrorBanner />
      <CopilotChatInput {...props} />
    </div>
  );
}

// CopilotKit passes `suggestionView` and `welcomeMessage` to the welcome screen.
// This screen draws neither, so they are pulled out of the props to keep them
// off the DOM element the rest is spread on.
/* eslint-disable @typescript-eslint/no-unused-vars */
function SidebarWelcomeScreen({
  input,
  suggestionView,
  welcomeMessage,
  className,
  ...props
}: React.ComponentProps<typeof CopilotSidebarView.WelcomeScreen>) {
  /* eslint-enable @typescript-eslint/no-unused-vars */
  return (
    <div
      className={cn("cpk:h-full cpk:flex cpk:flex-col", className)}
      {...props}>
      <div className='cpk:flex-1' />

      <div className='cpk:px-8 cpk:pb-4'>
        <div className='cpk:mx-auto cpk:flex cpk:max-w-3xl cpk:flex-col cpk:items-center'>
          <h2 className='cpk:mb-4 cpk:max-w-md cpk:text-center cpk:font-heading cpk:text-3xl cpk:font-medium cpk:leading-tight cpk:text-foreground'>
            {welcomeTitle}
          </h2>
          <div className='cpk:w-full'>{input}</div>
        </div>
      </div>
    </div>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  return <ShellInner>{children}</ShellInner>;
}

function ShellInner({ children }: { children: React.ReactNode }) {
  // The sidebar has no `instructions` prop in the v2 API; assistant guidance
  // reaches the agent as context instead.
  useAgentContext({
    description: "Assistant instructions",
    value: assistantInstructions,
  });

  // Subagents report each of their tool calls as a custom event; they feed the
  // run timeline. `updates: []` keeps this component from
  // re-rendering on every streamed message. Until the runtime has registered
  // the agent, `agent` is a provisional stand-in: subscribe to the real one only.
  const { agent, isReady } = useAgent({
    agentId: "pharma_shortage_agent",
    updates: [],
  });
  useEffect(() => {
    if (!isReady) return;
    const subscription = agent.subscribe({
      onRunStartedEvent: ({ input }) =>
        recordTimelineInput({
          type: "run_started",
          at: Date.now(),
          resume: (input.resume?.length ?? 0) > 0,
        }),
      onRunFinishedEvent: (params) =>
        recordTimelineInput({
          type: "run_finished",
          at: Date.now(),
          outcome: params.outcome,
          interruptReason:
            params.outcome === "interrupt"
              ? params.interrupts[0]?.reason
              : undefined,
        }),
      onRunErrorEvent: () =>
        recordTimelineInput({ type: "run_failed", at: Date.now() }),
      onRunFailed: () =>
        recordTimelineInput({ type: "run_failed", at: Date.now() }),
      onToolCallStartEvent: ({ event }) =>
        recordTimelineInput({
          type: "tool_start",
          at: Date.now(),
          toolCallId: event.toolCallId,
          name: event.toolCallName,
          parentMessageId: event.parentMessageId,
        }),
      onToolCallResultEvent: ({ event }) =>
        recordTimelineInput({
          type: "tool_result",
          at: Date.now(),
          toolCallId: event.toolCallId,
          content:
            typeof event.content === "string"
              ? event.content
              : JSON.stringify(event.content),
        }),
      onCustomEvent: ({ event }) => {
        if (event.name !== TIMELINE_STEP_EVENT) return;
        const step = parseTimelineStep(event.value);
        if (step)
          recordTimelineInput({ type: "step", at: Date.now(), step });
      },
    });
    return () => subscription.unsubscribe();
  }, [agent, isReady]);

  // Wildcard tool renderer: any tool not handled by a named hook gets a
  // persistent ToolCard.
  useRenderTool(
    {
      name: "*",
      render: ({ name, toolCallId, status, args, result }) => {
        const mappedStatus =
          status === ToolCallStatus.Complete
            ? "complete"
            : "inProgress";
        return (
          <ToolCard
            name={name}
            toolCallId={toolCallId}
            status={mappedStatus}
            args={args ?? {}}
            result={result}
          />
        );
      },
    },
    [],
  );

  useRequestApproval(); // Human-in-the-loop approval card

  // "Review the plan" on the Run tab opens the chat if it is closed, then puts
  // the focus on the plan card. A closed chat mounts its content late, so the
  // card is looked for over a few frames.
  const [chatOpen, setChatOpen] = useState(true);
  const planReviewRequests = usePlanReviewRequest();
  const [seenRequests, setSeenRequests] = useState(planReviewRequests);
  if (planReviewRequests !== seenRequests) {
    setSeenRequests(planReviewRequests);
    setChatOpen(true);
  }
  useEffect(() => {
    if (planReviewRequests === 0) return;
    let frame = 0;
    let tries = 0;
    const look = () => {
      if (focusLatestPlanCard() || ++tries >= 30) return;
      frame = requestAnimationFrame(look);
    };
    frame = requestAnimationFrame(look);
    return () => cancelAnimationFrame(frame);
  }, [planReviewRequests]);

  return (
    <div className='flex h-screen bg-muted'>
      <Sidebar />
      <main className='ml-18 flex-1 overflow-y-auto'>{children}</main>
      <CopilotSidebar
        agentId='pharma_shortage_agent'
        open={chatOpen}
        onOpenChange={setChatOpen}
        welcomeScreen={SidebarWelcomeScreen}
        input={
          InputWithRunError as unknown as typeof CopilotChatInput
        }
        messageView={{
          assistantMessage:
            HoverToolbarAssistantMessage as unknown as typeof CopilotChatAssistantMessage,
        }}
        labels={{
          modalHeaderTitle: chatTitle,
          welcomeMessageText: welcomeTitle,
        }}
      />
    </div>
  );
}
