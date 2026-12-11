from sqlalchemy import func

from database.connection import DATABASE_URL, SessionLocal
from langgraph.types import interrupt
from database.models import Orders, Payment, SupportTicket
from langchain_core.tools import tool
from knowledge_base.rag import (
    KNOWLEDGE_BASE_ID,
    create_vector_store,
    get_vector_store,
    search_documents,
)

@tool
def check_order_status(order_id: int):
    db = SessionLocal()
    try:
        order = db.query(Orders).filter(
            Orders.id == order_id
        ).first()
        if not order:
            return {
                "success":False,
                "message":"Order not found"
            }
        return {
            "success":True,
            "order_id": order_id,
            "customer_id": order.customer_id,
            "order_status": order.order_status,
            "total_amount": order.total_amount
        }
    finally:
        db.close()

@tool
def check_payment_status(order_id: int):
    db = SessionLocal()
    try:
        payment = db.query(Payment).filter(
            Payment.order_id == order_id
        ).first()
        if not payment:
            return {
                "success":False,
                "message":"Payment not found"
            }
        return {
            "success":True,
            "order_id": order_id,
            "transaction_id": payment.transaction_id,
            "payment_status": payment.payment_status,
            "amount": payment.amount
        }
    finally:
        db.close()

@tool
def check_existing_tickets(customer_id: int, order_id: int):
    db = SessionLocal()
    try:
        tickets = db.query(SupportTicket).filter(
            SupportTicket.customer_id == customer_id,
            SupportTicket.order_id == order_id
        ).all()
        if not tickets:
            return {
                "success": True,
                "tickets_found": False,
                "message": "No existing tickets found"
            }
        return {
            "success": True,
            "tickets_found": True,
            "tickets": [
                {
                    "ticket_id": ticket.id,
                    "order_id": ticket.order_id,
                    "issue": ticket.issue,
                    "status": ticket.status
                }
                for ticket in tickets
            ]
        }
    finally:
        db.close()

@tool
def search_knowledge_base(query: str):
    try:
        results = search_documents(query)
    except Exception:
        if KNOWLEDGE_BASE_ID or "sqlite" in DATABASE_URL:
            raise
        vector_store = get_vector_store()
        if vector_store._collection.count() == 0:
            vector_store = create_vector_store()
        results = vector_store.similarity_search(query, k=3)
    if not results:
        return "No relevant information found."
    response = []
    for document in results:
        response.append(
            f"""
            Source: {document.metadata.get("source", "Unknown")}
            Content: {document.page_content}
            """
        )
    return "\n\n".join(response)


@tool
def create_support_ticket(customer_id: int, order_id: int, issue: str):
    db = SessionLocal()
    try:
        order = db.query(Orders).filter(
            Orders.id == order_id,
            Orders.customer_id == customer_id
        ).first()
        if not order:
            return {
                "success": False,
                "message": "The order does not belong to the supplied customer."
            }
    finally:
        db.close()

    issue = issue.strip()
    if not issue:
        return {"success": False, "message": "A ticket issue is required."}

    db = SessionLocal()
    try:
        existing_ticket = db.query(SupportTicket.id).filter(
            SupportTicket.customer_id == customer_id,
            SupportTicket.order_id == order_id,
            func.lower(SupportTicket.status) == "open"
        ).first()
        if existing_ticket:
            return {
                "success": False,
                "message": "An open support ticket already exists for this order."
            }
    finally:
        db.close()

    approval = interrupt({
        "message": "Approve support ticket creation?",
        "customer_id": customer_id,
        "order_id": order_id,
        "issue": issue
    })

    if not isinstance(approval, dict) or approval.get("approved") is not True:
        return {
            "success": False,
            "message": "Ticket creation rejected by human."
        }

    db = SessionLocal()

    try:
        ticket = SupportTicket(
            customer_id=customer_id,
            order_id=order_id,
            issue=issue,
            status="open"
        )

        db.add(ticket)
        db.commit()
        db.refresh(ticket)

        return {
            "success": True,
            "ticket_id": ticket.id,
            "message": "Support ticket created successfully."
        }

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
