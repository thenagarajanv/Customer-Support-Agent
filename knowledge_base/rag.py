from pathlib import Path
import os
from dotenv import load_dotenv

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_aws import BedrockEmbeddings
from langchain_chroma import Chroma

BASE_DIR = Path(__file__).resolve().parent
CHROMA_DIR = BASE_DIR.parent / "chroma_db"
load_dotenv(BASE_DIR.parent / ".env")

embeddings = BedrockEmbeddings(
    model_id=os.getenv("BEDROCK_EMBEDDING_MODEL_ID", "amazon.titan-embed-text-v2:0"),
    region_name=os.getenv("AWS_REGION", os.getenv("AWS_DEFAULT_REGION", "us-east-1")),
)

def load_documents():

    documents = []

    file_names = [
        "payment_success.md",
        "refund_policy.md",
        "order_cancellation.md"
    ]

    for file_name in file_names:

        file_path = BASE_DIR / file_name

        content = file_path.read_text(encoding="utf-8")

        document = Document(
            page_content=content,
            metadata={"source": file_name}
        )

        documents.append(document)

    return documents

def split_documents(documents):

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=80
    )

    chunks = splitter.split_documents(documents)

    return chunks

def create_vector_store():

    documents = load_documents()

    chunks = split_documents(documents)

    vector_store = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=str(CHROMA_DIR),
        collection_name="support_policies"
    )

    return vector_store


def get_vector_store():
    return Chroma(
        persist_directory=str(CHROMA_DIR),
        embedding_function=embeddings,
        collection_name="support_policies"
    )

def search_documents(query: str):
    vector_store = get_vector_store()
    results = vector_store.similarity_search(
        query,
        k=3
    )
    return results
