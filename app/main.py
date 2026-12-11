from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from database.connection import Base, engine
from database import models
from api.routes import router
from api.telephony import router as telephony_router

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Customer Support Agent API",
    description="Order support API with retrieval augmented answers and approval gated ticket creation.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"]
)

app.include_router(router)
app.include_router(telephony_router)


@app.get("/")
def home():
    return {"message": "Customer Support Agent API is running"}
