"use client";

import {
  ToolCallStatus,
  useInterrupt,
  useRenderTool,
} from "@copilotkit/react-core/v2";
import { useEffect } from "react";
import { z } from "zod";
import { setApprovalPending } from "@/lib/approval-pending";
import { ApprovalReceipt } from "@/components/chat/approval-receipt";
import {
  ShortagePlanCard,
  type PlanArgs,
} from "@/components/chat/shortage-plan-card";

// The standard interrupt as the runtime delivers it: the tool's value sits
// under `metadata.langgraph.raw`.
type ApprovalInterrupt = {
  reason?: string;
  metadata?: { langgraph?: { raw?: { plan?: PlanArgs } } };
};

// The one place that knows where the plan sits inside the interrupt.
export function approvalPlan(interrupt: ApprovalInterrupt | null): PlanArgs | undefined {
  return interrupt?.reason === "request_approval"
    ? interrupt.metadata?.langgraph?.raw?.plan
    : undefined;
}

// Flags the approval as pending while its card is mounted. The flag clears when
// the user answers (`respond`) or when the card unmounts, which happens once the
// interrupt is no longer rendered, for example after a reset or a new thread.
function PendingMarker() {
  useEffect(() => {
    setApprovalPending(true);
    return () => setApprovalPending(false);
  }, []);
  return null;
}

export function useRequestApproval() {
  // The approval card itself comes from useInterrupt below: the agent's
  // native interrupt (`reason: "request_approval"`) pauses the run. Once
  // the user has answered, the tool call completes and this renderer leaves a
  // receipt in the thread. A reload starts a new thread, so a receipt is never
  // replayed. It also keeps
  // the wildcard `useRenderTool({ name: "*" })` from drawing a generic ToolCard.
  useRenderTool(
    {
      name: "request_approval",
      parameters: z.object({}),
      render: (props) =>
        props.status === ToolCallStatus.Complete ? (
          <ApprovalReceipt result={props.result} />
        ) : null,
    },
    [],
  );

  useInterrupt({
    agentId: "pharma_shortage_agent",
    enabled: (event) =>
      (event.value as ApprovalInterrupt | undefined)?.reason === "request_approval",
    render: ({ interrupt, resolve }) => {
      const args = approvalPlan(interrupt as ApprovalInterrupt | null);
      // The interrupt API requires an element; an empty fragment renders nothing.
      if (!args) return <></>;

      const respond = (result: unknown) => {
        setApprovalPending(false);
        resolve(result);
      };

      return (
        <>
          <PendingMarker />
          <ShortagePlanCard plan={args} respond={respond} />
        </>
      );
    },
  });
}
