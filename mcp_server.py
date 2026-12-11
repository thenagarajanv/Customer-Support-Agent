import anyio
from pydantic import BaseModel
from sqlalchemy import func
from mcp.server.fastmcp import Context, FastMCP

from database.connection import SessionLocal
from database.models import Orders, Payment, SupportTicket
from tools.tools import search_knowledge_base as knowledge_base_tool

mcp = FastMCP("Customer Support")


class TicketApproval(BaseModel):
    approved: bool


@mcp.tool(description="Look up the verified status and amount of an order by order ID.")
async def check_order_status(order_id: int) -> dict:
    return await anyio.to_thread.run_sync(_check_order_status, order_id)


def _check_order_status(order_id: int) -> dict:
    with SessionLocal() as db:
        order = db.query(Orders).filter(Orders.id == order_id).first()
        if not order:
            return {"success": False, "message": "Order not found"}
        return {
            "success": True,
            "order_id": order.id,
            "customer_id": order.customer_id,
            "order_status": order.order_status,
            "total_amount": str(order.total_amount),
        }


@mcp.tool(description="Look up the verified payment status for an order ID.")
async def check_payment_status(order_id: int) -> dict:
    return await anyio.to_thread.run_sync(_check_payment_status, order_id)


def _check_payment_status(order_id: int) -> dict:
    with SessionLocal() as db:
        payment = db.query(Payment).filter(Payment.order_id == order_id).first()
        if not payment:
            return {"success": False, "message": "Payment not found"}
        return {
            "success": True,
            "order_id": payment.order_id,
            "transaction_id": payment.transaction_id,
            "payment_status": payment.payment_status,
            "amount": str(payment.amount),
        }


@mcp.tool(description="Find support tickets for a customer and order.")
async def check_existing_tickets(customer_id: int, order_id: int) -> dict:
    return await anyio.to_thread.run_sync(_check_existing_tickets, customer_id, order_id)


def _check_existing_tickets(customer_id: int, order_id: int) -> dict:
    with SessionLocal() as db:
        tickets = db.query(SupportTicket).filter(
            SupportTicket.customer_id == customer_id,
            SupportTicket.order_id == order_id,
        ).all()
        return {
            "success": True,
            "tickets_found": bool(tickets),
            "tickets": [
                {
                    "ticket_id": ticket.id,
                    "order_id": ticket.order_id,
                    "issue": ticket.issue,
                    "status": ticket.status,
                }
                for ticket in tickets
            ],
        }


@mcp.tool(description="Search customer support policies and knowledge base documents.")
async def search_knowledge_base(query: str) -> str:
    return await anyio.to_thread.run_sync(knowledge_base_tool.invoke, {"query": query})


def _validate_ticket_request(customer_id: int, order_id: int, issue: str) -> str | None:
    normalized_issue = issue.strip()
    if not normalized_issue:
        return "A ticket issue is required."
    if len(normalized_issue) > 10000:
        return "The ticket issue must be 10000 characters or fewer."
    with SessionLocal() as db:
        order = db.query(Orders.id).filter(
            Orders.id == order_id,
            Orders.customer_id == customer_id,
        ).first()
        if not order:
            return "The order does not belong to the supplied customer."
        existing = db.query(SupportTicket.id).filter(
            SupportTicket.customer_id == customer_id,
            SupportTicket.order_id == order_id,
            func.lower(SupportTicket.status) == "open",
        ).first()
        if existing:
            return "An open support ticket already exists for this order."
    return None


def _create_approved_ticket(customer_id: int, order_id: int, issue: str) -> dict:
    with SessionLocal() as db, db.begin():
        order = db.query(Orders).filter(
            Orders.id == order_id,
            Orders.customer_id == customer_id,
        ).with_for_update().first()
        if not order:
            return {
                "success": False,
                "message": "The order does not belong to the supplied customer.",
            }
        existing = db.query(SupportTicket.id).filter(
            SupportTicket.customer_id == customer_id,
            SupportTicket.order_id == order_id,
            func.lower(SupportTicket.status) == "open",
        ).first()
        if existing:
            return {
                "success": False,
                "message": "An open support ticket already exists for this order.",
            }
        ticket = SupportTicket(
            customer_id=customer_id,
            order_id=order_id,
            issue=issue.strip(),
            status="open",
        )
        db.add(ticket)
        db.flush()
        return {
            "success": True,
            "ticket_id": ticket.id,
            "message": "Support ticket created successfully.",
        }


@mcp.tool(description="Create a support ticket only after the connected user approves the displayed ticket details.")
async def create_support_ticket(
    customer_id: int,
    order_id: int,
    issue: str,
    ctx: Context,
) -> dict:
    issue = issue.strip()
    validation_error = await anyio.to_thread.run_sync(
        _validate_ticket_request,
        customer_id,
        order_id,
        issue,
    )
    if validation_error:
        return {"success": False, "message": validation_error}
    approval = await ctx.elicit(
        f"Approve creating a support ticket for customer {customer_id}, order {order_id}? Issue: {issue}",
        schema=TicketApproval,
    )
    if approval.action != "accept" or not approval.data or approval.data.approved is not True:
        return {"success": False, "message": "Ticket creation was not approved."}
    return await anyio.to_thread.run_sync(
        _create_approved_ticket,
        customer_id,
        order_id,
        issue,
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
