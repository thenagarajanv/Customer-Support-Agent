
from pydantic import BaseModel, ConfigDict, EmailStr
from datetime import datetime
from decimal import Decimal
from typing import Optional


class CustomerBase(BaseModel):
    name: str
    email: EmailStr


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[EmailStr] = None


class CustomerResponse(CustomerBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrderBase(BaseModel):
    customer_id: int
    order_status: str
    total_amount: Decimal


class OrderCreate(OrderBase):
    pass


class OrderUpdate(BaseModel):
    order_status: Optional[str] = None
    total_amount: Optional[Decimal] = None


class OrderResponse(OrderBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


class PaymentBase(BaseModel):
    order_id: int
    transaction_id: Optional[str] = None
    payment_status: str
    amount: Decimal


class PaymentCreate(PaymentBase):
    pass


class PaymentUpdate(BaseModel):
    payment_status: Optional[str] = None
    transaction_id: Optional[str] = None


class PaymentResponse(PaymentBase):
    id: int

    model_config = ConfigDict(from_attributes=True)


class SupportTicketBase(BaseModel):
    customer_id: int
    order_id: Optional[int] = None
    issue: str


class SupportTicketCreate(SupportTicketBase):
    pass


class SupportTicketUpdate(BaseModel):
    issue: Optional[str] = None
    status: Optional[str] = None


class SupportTicketResponse(SupportTicketBase):
    id: int
    status: str

    model_config = ConfigDict(from_attributes=True)


class ConversationBase(BaseModel):
    customer_id: int


class ConversationCreate(ConversationBase):
    pass


class ConversationUpdate(BaseModel):
    status: Optional[str] = None


class ConversationResponse(ConversationBase):
    id: int
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MessageBase(BaseModel):
    conversation_id: int
    sender: str
    content: str


class MessageCreate(MessageBase):
    pass


class MessageResponse(MessageBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
