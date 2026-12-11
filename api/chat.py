import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.types import Command
from pydantic import BaseModel, Field

from agent.agent import agent

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["Chat"])

SYSTEM_PROMPT = (
    "You are a careful customer support assistant. Use database tools for all "
    "order, payment, and ticket facts. Use the knowledge base for policy questions. "
    "Never invent records or policy details. If a tool returns no evidence or fails, "
    "say what could not be verified. Keep answers clear and concise. Request human "
    "approval before creating a support ticket, and never claim it was created "
    "unless the tool confirms it."
)


class ChatStreamRequest(BaseModel):
    thread_id: str = Field(min_length=1, max_length=128)
    message: str | None = Field(default=None, max_length=10000)
    approved: bool | None = None


def _sse(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, default=str, ensure_ascii=False)}\n\n"


def _text_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and isinstance(block.get("text"), str)
        )
    return ""


def _interrupt_payload(snapshot) -> dict[str, Any] | None:
    for task in snapshot.tasks:
        for interrupt in task.interrupts:
            if isinstance(interrupt.value, dict):
                return interrupt.value
            return {"message": str(interrupt.value)}
    return None


async def _event_stream(payload: ChatStreamRequest) -> AsyncIterator[str]:
    config = {"configurable": {"thread_id": payload.thread_id}}
    if payload.approved is not None:
        graph_input = Command(resume={"approved": payload.approved})
        yield _sse("status", {"message": "Resuming after approval"})
    else:
        if not payload.message or not payload.message.strip():
            yield _sse("error", {"message": "Enter a message to start the chat."})
            return
        snapshot = await agent.aget_state(config)
        if snapshot.values.get("messages"):
            messages = [HumanMessage(content=payload.message.strip())]
        else:
            messages = [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=payload.message.strip()),
            ]
        graph_input = {"messages": messages}
        yield _sse("status", {"message": "Starting support agent"})

    try:
        async for item in agent.astream_events(graph_input, config=config, version="v2"):
            event_name = item.get("event")
            event_data = item.get("data", {})
            if event_name == "on_chat_model_start":
                yield _sse("thinking", {"message": "Bedrock is reviewing the request"})
            elif event_name == "on_chat_model_stream":
                token = _text_content(getattr(event_data.get("chunk"), "content", ""))
                if token:
                    yield _sse("token", {"text": token})
            elif event_name == "on_tool_start":
                yield _sse(
                    "tool_start",
                    {
                        "name": item.get("name", "support_tool"),
                        "input": event_data.get("input", {}),
                    },
                )
            elif event_name == "on_tool_end":
                output = event_data.get("output", "")
                if hasattr(output, "content"):
                    output = output.content
                yield _sse(
                    "tool_end",
                    {
                        "name": item.get("name", "support_tool"),
                        "output": output,
                    },
                )

        snapshot = await agent.aget_state(config)
        approval = _interrupt_payload(snapshot)
        if approval:
            yield _sse("approval_required", approval)
        else:
            messages = snapshot.values.get("messages", [])
            final_message = next(
                (message for message in reversed(messages) if getattr(message, "type", None) == "ai"),
                None,
            )
            yield _sse("done", {"answer": _text_content(getattr(final_message, "content", ""))})
    except Exception as exc:
        logger.exception("chat_stream_failed thread_id=%s", payload.thread_id)
        yield _sse("error", {"message": "The support assistant could not complete this request."})


@router.post("/stream")
async def stream_chat(payload: ChatStreamRequest):
    return StreamingResponse(
        _event_stream(payload),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )
