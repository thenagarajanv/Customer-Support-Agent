# Customer Support Agent

A local customer support assistant that checks order and payment records, retrieves relevant policy guidance, and asks for human approval before opening a support ticket. The project combines a FastAPI service and relational data model with a LangGraph tool-calling workflow and a Chroma-backed policy search.

## What it does

- Exposes CRUD endpoints for customers, orders, payments, tickets, conversations, and messages.
- Exposes support lookups and approval-gated ticket creation through a local MCP server.
- Uses an Amazon Bedrock chat model to choose among narrowly scoped support tools.
- Looks up order, payment, and existing-ticket data in PostgreSQL.
- Retrieves excerpts from Markdown policy documents using embeddings and Chroma.
- Interrupts the agent workflow and waits for a human decision before creating a ticket.
- Keeps agent conversation state in an in-memory LangGraph checkpointer for local demonstrations.

## Architecture

```text
Customer / API client
        |
        v
FastAPI routes ----------> SQLAlchemy ----------> PostgreSQL
        |
        +--> LangGraph agent --> Amazon Bedrock chat model
                  |                    |
                  |                    +--> tool selection
                  +--> support tools ------> PostgreSQL
                  +--> policy search ------> Bedrock embeddings --> Chroma
                  +--> approval interrupt --> human decision
```

The REST API and the agent are separate entry points. API routes manage application records; `agent/agent.py` runs the conversational workflow. The current checkpoint store is in memory, so conversation state is lost when the process stops.

## Stack and concepts

| Area | Technology | Concepts used |
| --- | --- | --- |
| API | FastAPI, Pydantic | REST endpoints, dependency injection, request validation, response schemas, OpenAPI docs |
| Persistence | SQLAlchemy, PostgreSQL, psycopg | ORM models, relationships, foreign keys, sessions, transaction commit and rollback |
| Agent workflow | LangChain, LangGraph | Tool calling, graph state, conditional routing, tool execution, checkpointing |
| Agent interoperability | MCP Python SDK | Local stdio tools with user approval for ticket writes |
| Model inference | Amazon Bedrock, LangChain AWS | Managed chat and embedding models |
| Knowledge retrieval | Chroma, LangChain text splitters | Document loading, chunking, embeddings, vector similarity search, retrieval augmented generation |
| Human oversight | LangGraph interrupts | Approval gate around a database write with a resumable workflow |
| Configuration | python-dotenv, environment variables | External configuration and separation of secrets from source control |

## Requirements

- Python 3.11 or newer
- PostgreSQL
- An AWS account with Amazon Bedrock model access enabled in your chosen region
- AWS credentials available through the standard AWS credential chain (such as an IAM Identity Center profile or environment credentials)

## Setup

Run these commands from this directory:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` with the PostgreSQL connection string and Bedrock settings. Create the database named in `DATABASE_URL`. Configure AWS credentials using your normal AWS CLI or workload identity setup; do not put access keys in `.env`.

```powershell
aws sso login --profile my-profile
$env:AWS_PROFILE = "my-profile"
```

Set `AWS_PROFILE` in your shell when using a named profile. `AWS_REGION`, `BEDROCK_CHAT_MODEL_ID`, and `BEDROCK_EMBEDDING_MODEL_ID` can be changed in `.env`; make sure the selected models are available in that region and enabled for your account. Set `BEDROCK_KNOWLEDGE_BASE_ID` to an existing Bedrock Knowledge Base ID to retrieve policies from that AWS Knowledge Base. The caller also needs `bedrock:Retrieve` permission for it. Keep `.env` local; `.env.example` contains placeholders only.

## Run the API

```powershell
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the interactive API reference. The application creates missing tables at startup for this demo. Use a migration tool such as Alembic before evolving a production database schema.

## React support chat

The React interface streams model text, tool calls, tool results, and ticket approval requests from the LangGraph support agent. The agent can search policy documents through the configured Bedrock Knowledge Base or the local Chroma fallback.

Start the API in one terminal, then start the React development server from another:

```powershell
uvicorn app.main:app --reload
cd frontend
npm.cmd install
npm.cmd run dev
```

Open the local URL printed by Vite. The frontend connects to `http://127.0.0.1:8000` by default. Set `VITE_API_URL` in `frontend/.env.local` to use another API URL, and include the frontend origin in `FRONTEND_ORIGINS` in the backend `.env`. Ticket creation pauses the stream and presents approval controls in the chat.

## Voice support with ElevenLabs and Twilio

The telephony integration keeps the phone number and call control in Twilio. Each signed inbound call is registered with the configured ElevenLabs Conversational AI agent, and the returned TwiML connects the call to that agent. The outbound API starts a Twilio call and uses the same registration flow when the call is answered.

Set `PUBLIC_BASE_URL` to the HTTPS origin where this API is publicly reachable, without a trailing slash. Set `ELEVENLABS_API_KEY`, `ELEVENLABS_AGENT_ID`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`, and a high-entropy `TELEPHONY_API_KEY` in the deployment secret manager. Do not use the example values in production. Configure the ElevenLabs agent's input and output audio formats to μ-law 8000 Hz for Twilio calls.

To set the ElevenLabs agent's opening greeting from `.env`, run this script from the project directory:

```powershell
python scripts/update_elevenlabs_greeting.py
```

It updates the configured agent's first message to “Thank you for calling customer support! How can I help you today?” The script requires `ELEVENLABS_API_KEY` and `ELEVENLABS_AGENT_ID`; it changes the remote ElevenLabs agent configuration when run.

Set the Twilio phone number's inbound Voice webhook to `https://<your-domain>/telephony/twilio/inbound` using HTTP POST. The `TELEPHONY_API_KEY` protects outbound call creation:

```http
POST /telephony/calls
Authorization: Bearer <TELEPHONY_API_KEY>
Content-Type: application/json

{"to_number":"+15551234567"}
```

Twilio signatures are checked against the externally configured `PUBLIC_BASE_URL` and the incoming request form. The public URL must match the URL Twilio calls, including any externally visible path prefix. Restrict the outbound endpoint further at the gateway with authentication, per-customer authorization, rate limits, and call consent controls before exposing it to customers. Use a managed secret store and HTTPS in production.

### Latency and concurrent calls

The API logs total HTTP request duration plus separate durations for ElevenLabs call registration, Twilio outbound call creation, and Bedrock chat invocations. Capture application logs in your hosting platform and compare percentiles (especially p95 and p99) under representative traffic. These timings cover this application's work; the caller's speech-to-first-audio turn latency is handled inside ElevenLabs and Twilio and must be measured in their conversation/call analytics as well. No calls-per-second or simultaneous-call capacity has been load-tested yet.

Database pool limits can be tuned with `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_POOL_TIMEOUT_SECONDS`, and `DB_CONNECT_TIMEOUT_SECONDS`. Per API worker, the maximum open database connections are approximately `DB_POOL_SIZE + DB_MAX_OVERFLOW`; multiply that by the number of worker processes and keep the total within the database's connection budget. Also check Twilio and ElevenLabs concurrency quotas and the hosting platform's worker/thread limits before increasing call volume. The ElevenLabs SDK timeout is configurable with `ELEVENLABS_API_TIMEOUT_SECONDS` (15 seconds by default), which prevents a stalled call-registration request from occupying a worker for the SDK's much longer default timeout.

This connects phone calls to the configured ElevenLabs agent; the agent's knowledge base, behavior, and tool webhooks must be configured in ElevenLabs to use customer support data. The existing REST API is unauthenticated and the application still creates tables at import time, so the repository as a whole needs additional production hardening before public deployment.

## Prepare policy search

Policy search uses the AWS Knowledge Base configured by `BEDROCK_KNOWLEDGE_BASE_ID` when the ID is set. Otherwise, the first query builds a local Chroma collection from the Markdown files under `knowledge_base/`, using the Bedrock embedding model. AWS credentials must be available in either mode; Knowledge Base mode also requires `bedrock:Retrieve` permission. The local `chroma_db/` directory is ignored by Git. If changing embedding models after building the local collection, remove `chroma_db/` and rebuild it so all vectors use the same embedding dimensions and model.

## Connect an MCP client (including a Bedrock-backed client)

This project includes an MCP server that exposes order, payment, ticket, and policy lookup tools, plus approval-gated ticket creation. It runs separately from FastAPI over local standard input and output.

The MCP server provides tools; it is not the conversational model host. To use Amazon Bedrock with these tools, configure your MCP client/host to use a Bedrock chat model and register this server as an MCP tool server. The client chooses when to call the tools. The policy-search tool uses the configured Bedrock Knowledge Base when `BEDROCK_KNOWLEDGE_BASE_ID` is set; otherwise, it uses the local Chroma collection and Bedrock embeddings. AWS credentials and the required Bedrock access must be available to the server process. This integration does not use ElevenLabs or Twilio.

Install dependencies and start the server from this directory:

```powershell
python -m pip install -r requirements.txt
python mcp_server.py
```

To connect an MCP client, configure a local stdio server with the absolute path to your Python executable and `mcp_server.py`. For example:

```json
{
  "mcpServers": {
    "customer-support": {
      "command": "C:\\path\\to\\python.exe",
      "args": ["C:\\path\\to\\customer_support_agent\\mcp_server.py"]
    }
  }
}
```

The MCP client must support elicitation to create a ticket. The server displays the customer ID, order ID, and issue for approval, then rechecks order ownership and duplicate open tickets before saving. If the client cannot request user approval, ticket creation fails without writing to the database. The MCP server uses the same `.env`, PostgreSQL database, and Bedrock policy-search setup as the application. Keep this stdio server restricted to trusted local MCP clients because its lookup tools can access customer support records.

## Run the agent demo

Create a customer, an order, and (if needed) a payment using the API docs. Then start the agent:

```powershell
python -m agent.agent
```

The example asks about order `1`. If the agent requests a ticket, the graph pauses and the terminal asks for approval. Enter `yes` to approve or any other answer to reject. The tool checks customer/order ownership and the approval result before writing.

## Guardrails and scope

- Tool-backed database results are the source of truth; the model should not invent statuses or ticket identifiers.
- The agent has read tools for order, payment, and duplicate-ticket checks.
- Ticket creation is an explicit write and requires human approval.
- Ticket creation validates that the order belongs to the supplied customer and rejects blank issue text.
- Policies tell the agent not to claim a refund, cancellation, or confirmation without verified evidence.
- The demo does not execute payments, refunds, cancellations, or order changes.
- API endpoints are not authenticated. Do not expose this demo to a public network or use real customer data without adding authentication, authorization, rate limits, and privacy controls.
- In-memory agent checkpoints and `create_all` startup schema creation are suitable for a demo, not durable production operations.

## Repository hygiene

`.gitignore` excludes `.env` files, virtual environments, Python bytecode, local databases, and generated Chroma data. Before publishing, check that no credentials were committed in an earlier revision:

```powershell
git status --short
git check-ignore .env
```

If a real credential has ever been committed, rotate it and remove it from Git history before publishing. Ignore rules do not erase existing history.

## Project layout

```text
agent/          LangGraph support workflow and local demo
api/            FastAPI CRUD routes
app/            FastAPI application entry point
frontend/       React chat interface with live agent and tool activity
database/       SQLAlchemy models, schemas, and connection setup
knowledge_base/ Policy documents and vector retrieval
mcp_server.py   Local MCP tools for support data and approved ticket creation
tools/          Agent tools and approval-gated ticket creation
```
