
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from database.connection import get_db
from database.models import (
    Customer,
    Orders,
    Payment,
    SupportTicket,
    Conversation,
    Message
)

from database.schemas import (
    CustomerCreate,
    CustomerUpdate,
    CustomerResponse,
    OrderCreate,
    OrderUpdate,
    OrderResponse,
    PaymentCreate,
    PaymentUpdate,
    PaymentResponse,
    SupportTicketCreate,
    SupportTicketUpdate,
    SupportTicketResponse,
    ConversationCreate,
    ConversationUpdate,
    ConversationResponse,
    MessageCreate,
    MessageResponse
)


router = APIRouter()


@router.post(
    "/customers/",
    response_model=CustomerResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Customers"]
)
def create_customer(
    customer: CustomerCreate,
    db: Session = Depends(get_db)
):
    existing = db.query(Customer).filter(
        Customer.email == customer.email
    ).first()

    if existing:
        raise HTTPException(
            status_code=409,
            detail="Customer email already exists"
        )

    new_customer = Customer(
        name=customer.name,
        email=customer.email
    )

    db.add(new_customer)
    db.commit()
    db.refresh(new_customer)

    return new_customer


@router.get(
    "/customers/",
    response_model=list[CustomerResponse],
    tags=["Customers"]
)
def get_customers(db: Session = Depends(get_db)):
    return db.query(Customer).all()


@router.get(
    "/customers/{customer_id}",
    response_model=CustomerResponse,
    tags=["Customers"]
)
def get_customer(
    customer_id: int,
    db: Session = Depends(get_db)
):
    customer = db.query(Customer).filter(
        Customer.id == customer_id
    ).first()

    if not customer:
        raise HTTPException(404, "Customer not found")

    return customer


@router.patch(
    "/customers/{customer_id}",
    response_model=CustomerResponse,
    tags=["Customers"]
)
def update_customer(
    customer_id: int,
    customer_data: CustomerUpdate,
    db: Session = Depends(get_db)
):
    customer = db.query(Customer).filter(
        Customer.id == customer_id
    ).first()

    if not customer:
        raise HTTPException(404, "Customer not found")

    update_data = customer_data.model_dump(exclude_unset=True)

    if "email" in update_data and update_data["email"] is not None:
        existing = db.query(Customer).filter(
            Customer.email == update_data["email"],
            Customer.id != customer_id
        ).first()

        if existing:
            raise HTTPException(409, "Email already belongs to another customer")

    for key, value in update_data.items():
        setattr(customer, key, value)

    db.commit()
    db.refresh(customer)

    return customer


@router.delete(
    "/customers/{customer_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Customers"]
)
def delete_customer(
    customer_id: int,
    db: Session = Depends(get_db)
):
    customer = db.query(Customer).filter(
        Customer.id == customer_id
    ).first()

    if not customer:
        raise HTTPException(404, "Customer not found")

    db.delete(customer)
    db.commit()

    return None


@router.post(
    "/orders/",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Orders"]
)
def create_order(
    order: OrderCreate,
    db: Session = Depends(get_db)
):
    customer = db.query(Customer).filter(
        Customer.id == order.customer_id
    ).first()

    if not customer:
        raise HTTPException(404, "Customer not found")

    new_order = Orders(**order.model_dump())

    db.add(new_order)
    db.commit()
    db.refresh(new_order)

    return new_order


@router.get(
    "/orders/",
    response_model=list[OrderResponse],
    tags=["Orders"]
)
def get_orders(db: Session = Depends(get_db)):
    return db.query(Orders).all()


@router.get(
    "/orders/{order_id}",
    response_model=OrderResponse,
    tags=["Orders"]
)
def get_order(
    order_id: int,
    db: Session = Depends(get_db)
):
    order = db.query(Orders).filter(
        Orders.id == order_id
    ).first()

    if not order:
        raise HTTPException(404, "Order not found")

    return order


@router.patch(
    "/orders/{order_id}",
    response_model=OrderResponse,
    tags=["Orders"]
)
def update_order(
    order_id: int,
    order_data: OrderUpdate,
    db: Session = Depends(get_db)
):
    order = db.query(Orders).filter(
        Orders.id == order_id
    ).first()

    if not order:
        raise HTTPException(404, "Order not found")

    update_data = order_data.model_dump(exclude_unset=True)

    for key, value in update_data.items():
        setattr(order, key, value)

    db.commit()
    db.refresh(order)

    return order


@router.delete(
    "/orders/{order_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Orders"]
)
def delete_order(
    order_id: int,
    db: Session = Depends(get_db)
):
    order = db.query(Orders).filter(
        Orders.id == order_id
    ).first()

    if not order:
        raise HTTPException(404, "Order not found")

    db.delete(order)
    db.commit()

    return None


@router.post(
    "/payments/",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Payments"]
)
def create_payment(
    payment: PaymentCreate,
    db: Session = Depends(get_db)
):
    order = db.query(Orders).filter(
        Orders.id == payment.order_id
    ).first()

    if not order:
        raise HTTPException(404, "Order not found")

    existing = db.query(Payment).filter(
        Payment.order_id == payment.order_id
    ).first()

    if existing:
        raise HTTPException(409, "Payment already exists for this order")

    if payment.transaction_id:
        existing_transaction = db.query(Payment).filter(
            Payment.transaction_id == payment.transaction_id
        ).first()

        if existing_transaction:
            raise HTTPException(409, "Transaction ID already exists")

    new_payment = Payment(**payment.model_dump())

    db.add(new_payment)
    db.commit()
    db.refresh(new_payment)

    return new_payment


@router.get(
    "/payments/",
    response_model=list[PaymentResponse],
    tags=["Payments"]
)
def get_payments(db: Session = Depends(get_db)):
    return db.query(Payment).all()


@router.get(
    "/payments/{payment_id}",
    response_model=PaymentResponse,
    tags=["Payments"]
)
def get_payment(
    payment_id: int,
    db: Session = Depends(get_db)
):
    payment = db.query(Payment).filter(
        Payment.id == payment_id
    ).first()

    if not payment:
        raise HTTPException(404, "Payment not found")

    return payment


@router.patch(
    "/payments/{payment_id}",
    response_model=PaymentResponse,
    tags=["Payments"]
)
def update_payment(
    payment_id: int,
    payment_data: PaymentUpdate,
    db: Session = Depends(get_db)
):
    payment = db.query(Payment).filter(
        Payment.id == payment_id
    ).first()

    if not payment:
        raise HTTPException(404, "Payment not found")

    update_data = payment_data.model_dump(exclude_unset=True)

    if "transaction_id" in update_data and update_data["transaction_id"]:
        existing = db.query(Payment).filter(
            Payment.transaction_id == update_data["transaction_id"],
            Payment.id != payment_id
        ).first()

        if existing:
            raise HTTPException(409, "Transaction ID already exists")

    for key, value in update_data.items():
        setattr(payment, key, value)

    db.commit()
    db.refresh(payment)

    return payment


@router.delete(
    "/payments/{payment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Payments"]
)
def delete_payment(
    payment_id: int,
    db: Session = Depends(get_db)
):
    payment = db.query(Payment).filter(
        Payment.id == payment_id
    ).first()

    if not payment:
        raise HTTPException(404, "Payment not found")

    db.delete(payment)
    db.commit()

    return None


@router.post(
    "/tickets/",
    response_model=SupportTicketResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Support Tickets"]
)
def create_ticket(
    ticket: SupportTicketCreate,
    db: Session = Depends(get_db)
):
    customer = db.query(Customer).filter(
        Customer.id == ticket.customer_id
    ).first()

    if not customer:
        raise HTTPException(404, "Customer not found")

    if ticket.order_id is not None:
        order = db.query(Orders).filter(
            Orders.id == ticket.order_id
        ).first()

        if not order:
            raise HTTPException(404, "Order not found")

    new_ticket = SupportTicket(**ticket.model_dump())

    db.add(new_ticket)
    db.commit()
    db.refresh(new_ticket)

    return new_ticket


@router.get(
    "/tickets/",
    response_model=list[SupportTicketResponse],
    tags=["Support Tickets"]
)
def get_tickets(db: Session = Depends(get_db)):
    return db.query(SupportTicket).all()


@router.get(
    "/tickets/{ticket_id}",
    response_model=SupportTicketResponse,
    tags=["Support Tickets"]
)
def get_ticket(
    ticket_id: int,
    db: Session = Depends(get_db)
):
    ticket = db.query(SupportTicket).filter(
        SupportTicket.id == ticket_id
    ).first()

    if not ticket:
        raise HTTPException(404, "Ticket not found")

    return ticket


@router.patch(
    "/tickets/{ticket_id}",
    response_model=SupportTicketResponse,
    tags=["Support Tickets"]
)
def update_ticket(
    ticket_id: int,
    ticket_data: SupportTicketUpdate,
    db: Session = Depends(get_db)
):
    ticket = db.query(SupportTicket).filter(
        SupportTicket.id == ticket_id
    ).first()

    if not ticket:
        raise HTTPException(404, "Ticket not found")

    update_data = ticket_data.model_dump(exclude_unset=True)

    for key, value in update_data.items():
        setattr(ticket, key, value)

    db.commit()
    db.refresh(ticket)

    return ticket


@router.delete(
    "/tickets/{ticket_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Support Tickets"]
)
def delete_ticket(
    ticket_id: int,
    db: Session = Depends(get_db)
):
    ticket = db.query(SupportTicket).filter(
        SupportTicket.id == ticket_id
    ).first()

    if not ticket:
        raise HTTPException(404, "Ticket not found")

    db.delete(ticket)
    db.commit()

    return None

@router.post(
    "/conversations/",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Conversations"]
)
def create_conversation(
    conversation: ConversationCreate,
    db: Session = Depends(get_db)
):
    customer = db.query(Customer).filter(
        Customer.id == conversation.customer_id
    ).first()

    if not customer:
        raise HTTPException(404, "Customer not found")

    new_conversation = Conversation(**conversation.model_dump())

    db.add(new_conversation)
    db.commit()
    db.refresh(new_conversation)

    return new_conversation


@router.get(
    "/conversations/",
    response_model=list[ConversationResponse],
    tags=["Conversations"]
)
def get_conversations(db: Session = Depends(get_db)):
    return db.query(Conversation).all()


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationResponse,
    tags=["Conversations"]
)
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db)
):
    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()

    if not conversation:
        raise HTTPException(404, "Conversation not found")

    return conversation


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ConversationResponse,
    tags=["Conversations"]
)
def update_conversation(
    conversation_id: int,
    conversation_data: ConversationUpdate,
    db: Session = Depends(get_db)
):
    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()

    if not conversation:
        raise HTTPException(404, "Conversation not found")

    update_data = conversation_data.model_dump(exclude_unset=True)

    for key, value in update_data.items():
        setattr(conversation, key, value)

    db.commit()
    db.refresh(conversation)

    return conversation


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Conversations"]
)
def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db)
):
    conversation = db.query(Conversation).filter(
        Conversation.id == conversation_id
    ).first()

    if not conversation:
        raise HTTPException(404, "Conversation not found")

    db.delete(conversation)
    db.commit()

    return None

@router.post(
    "/messages/",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Messages"]
)
def create_message(
    message: MessageCreate,
    db: Session = Depends(get_db)
):
    conversation = db.query(Conversation).filter(
        Conversation.id == message.conversation_id
    ).first()

    if not conversation:
        raise HTTPException(404, "Conversation not found")

    new_message = Message(**message.model_dump())

    db.add(new_message)
    db.commit()
    db.refresh(new_message)

    return new_message


@router.get(
    "/messages/",
    response_model=list[MessageResponse],
    tags=["Messages"]
)
def get_messages(db: Session = Depends(get_db)):
    return db.query(Message).all()


@router.get(
    "/messages/{message_id}",
    response_model=MessageResponse,
    tags=["Messages"]
)
def get_message(
    message_id: int,
    db: Session = Depends(get_db)
):
    message = db.query(Message).filter(
        Message.id == message_id
    ).first()

    if not message:
        raise HTTPException(404, "Message not found")

    return message


@router.delete(
    "/messages/{message_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Messages"]
)
def delete_message(
    message_id: int,
    db: Session = Depends(get_db)
):
    message = db.query(Message).filter(
        Message.id == message_id
    ).first()

    if not message:
        raise HTTPException(404, "Message not found")

    db.delete(message)
    db.commit()

    return None
