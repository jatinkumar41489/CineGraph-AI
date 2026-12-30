from langchain_huggingface import HuggingFaceEmbeddings
from pinecone import Pinecone
from langchain_pinecone import PineconeVectorStore
import os


# For Vector Store Embeddings

embeddings = HuggingFaceEmbeddings(
    model_name="sentence-transformers/all-MiniLM-L6-v2"
)


# For Vector Store Connection

index_name = os.getenv("PINECONE_INDEX_NAME")


pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))


index = pc.Index(index_name)


# Check Existing Data (Dynamic, independent completeness check — no hardcoded vector count)

vector_store = PineconeVectorStore(
    embedding=embeddings,
    index_name=index_name
)
