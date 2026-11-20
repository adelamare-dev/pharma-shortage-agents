import { HttpAgent } from "@ag-ui/client";
import {
  CopilotRuntime,
  createCopilotRuntimeHandler,
} from "@copilotkit/runtime/v2";

import { refuseForeignRequest } from "@/lib/request-guard";

const runtime = new CopilotRuntime({
  agents: {
    pharma_shortage_agent: new HttpAgent({
      url:
        process.env.REMOTE_ACTION_URL ||
        "http://127.0.0.1:8123/copilotkit/agents/pharma_shortage_agent",
    }),
  },
});

// No `cors` option on purpose: `refuseForeignRequest` does not check `Origin`
// on GET, so enabling CORS would make the GET routes readable cross-site.
const handler = createCopilotRuntimeHandler({
  runtime,
  basePath: "/api/copilotkit",
});

export const GET = (request: Request) => refuseForeignRequest(request) ?? handler(request);
export const POST = (request: Request) => refuseForeignRequest(request) ?? handler(request);
