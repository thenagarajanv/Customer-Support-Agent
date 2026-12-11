# Concepts demonstrated

This project is a compact example of an AI support workflow connected to structured business data and written policy content.

## API and validation

FastAPI maps HTTP methods and paths to Python functions. Pydantic request models validate incoming JSON, while response models shape returned records. A database session is injected into each route and closed when the request finishes. FastAPI generates the interactive OpenAPI documentation from these declarations.

## Relational data modeling

SQLAlchemy maps Python classes to relational tables. Foreign keys connect customers to orders and tickets, orders to payments, and conversations to messages. Relationships expose connected records at the ORM layer. Database constraints such as unique customer emails and one payment per order protect important invariants.

## Tool-using agents

The language model is bound to a limited set of typed tools. LangGraph stores the conversation as graph state, sends model-selected tool calls through a tool node, and routes tool results back to the model. This keeps database access in ordinary Python functions instead of asking the model to produce or execute SQL.

## Retrieval augmented generation

Policy search uses an Amazon Bedrock Knowledge Base when `BEDROCK_KNOWLEDGE_BASE_ID` is configured. Without that ID, policy files are loaded as documents, split into overlapping chunks, embedded by Amazon Bedrock, and stored in local Chroma. Retrieved passages give the model policy context; they are separate from live order and payment facts, which come from the database tools.

## Human approval for writes

LangGraph's interrupt mechanism pauses the workflow before ticket creation. The caller resumes the same thread with an approval decision. The tool validates the order/customer relationship and requires an explicit positive decision before committing the new ticket. This is a human-in-the-loop pattern for side effects.

## Configuration and local state

Database connection details and Bedrock model settings come from environment variables. AWS credentials use the standard AWS credential chain and should not be stored in `.env`. The real `.env` file belongs on the developer's machine and is ignored by Git. PostgreSQL stores business records; Chroma stores generated retrieval data; the current LangGraph checkpointer stores state only in process memory.

## Deliberate demo limitations

The project has no user authentication or authorization, no rate limiting, and no durable checkpoint backend. Startup creates tables directly instead of applying versioned migrations. These are explicit areas to address before production use, rather than capabilities this demo claims to provide.
