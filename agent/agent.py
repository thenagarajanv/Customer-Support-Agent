import os
import logging
from time import perf_counter
from pathlib import Path

from dotenv import load_dotenv
from langchain_aws import ChatBedrockConverse
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import MessagesState, StateGraph, START
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from langchain_core.runnables import RunnableConfig

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

logger = logging.getLogger(__name__)

from tools.tools import (
    check_order_status,
    check_payment_status,
    check_existing_tickets,
    search_knowledge_base,
    create_support_ticket
)

tools = [
    check_order_status,
    check_payment_status,
    check_existing_tickets,
    search_knowledge_base,
    create_support_ticket
]

llm = ChatBedrockConverse(
    model=os.getenv("BEDROCK_CHAT_MODEL_ID", "anthropic.claude-3-5-haiku-20241022-v1:0"),
    region_name=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "us-east-1")),
    temperature=0
)

llm_with_tool = llm.bind_tools(tools)

async def call_model(state: MessagesState):
    started_at = perf_counter()
    try:
        response = None
        async for chunk in llm_with_tool.astream(state["messages"]):
            response = chunk if response is None else response + chunk
        if response is None:
            raise RuntimeError("Bedrock returned an empty response stream")
    except Exception:
        logger.exception(
            "bedrock_chat_failed duration_ms=%.1f",
            (perf_counter() - started_at) * 1000,
        )
        raise
    logger.info(
        "bedrock_chat_completed duration_ms=%.1f tool_calls=%d",
        (perf_counter() - started_at) * 1000,
        len(getattr(response, "tool_calls", [])),
    )
    return {
        "messages": [response]
    }

builder = StateGraph(MessagesState)

builder.add_node("agent", call_model)
builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")

checkpointer = InMemorySaver()

agent = builder.compile(
    checkpointer=checkpointer
)


if __name__ == "__main__":

    config: RunnableConfig = {
        "configurable": {
            "thread_id": "customer-1"
        }
    }   

    customer_message = """
    My payment was deducted but my order is not confirmed.
    Please check my order with order ID 1.
    """

    result = agent.invoke(
        {
            "messages": [
                SystemMessage(
                    content=(
                        "You are a customer support assistant. "
                        "Check order, payment and existing tickets using tools. "
                        "If the order has a payment/order mismatch and no existing "
                        "ticket, request support ticket creation using the "
                        "create_support_ticket tool. Use the customer_id returned "
                        "by the order tool. Never invent database results. "
                        "Never claim a ticket was created unless the tool confirms it."
                    )
                ),
                HumanMessage(content=customer_message)
            ]
        },
        config=config
    )

    if result.get("__interrupt__"):

        print("\nHuman approval required:")
        print(result["__interrupt__"])

        decision = input(
            "\nApprove ticket creation? (yes/no): "
        ).strip().lower()

        approved = decision == "yes"

        result = agent.invoke(
            Command(
                resume={
                    "approved": approved
                }
            ),
            config=config
        )

    print("\nFinal Customer Response:\n")
    print(result["messages"][-1].content)
