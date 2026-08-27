from pathlib import Path
import chromadb
from openai import OpenAI
from backend.config import settings
from backend.graph import build_rag_graph, run_rag_graph

class RAGEngine:
    def __init__(self):
        Path(settings.CHROMA_PATH).mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=settings.CHROMA_PATH)
        self.collection = self.client.get_or_create_collection(
            name=settings.COLLECTION_NAME
        )
        self.llm = OpenAI(
            api_key=settings.LLM_API_KEY,
            base_url=settings.LLM_BASE_URL or None
        ) if settings.LLM_API_KEY else None
        # retrieve -> generate, with a query-rewrite retry when the first
        # pass comes back empty. See backend/graph.py.
        self._graph = build_rag_graph(self)

    def count(self):
        return self.collection.count()

    def clear(self):
        self.client.delete_collection(settings.COLLECTION_NAME)
        self.collection = self.client.get_or_create_collection(
            name=settings.COLLECTION_NAME
        )

    def ingest_documents(self, docs):
        total = 0
        for doc in docs:
            chunks = self._chunk(doc["text"])
            for i, chunk in enumerate(chunks):
                doc_id = f'{doc["url"]}::{i}'
                # Prefix the title into the embedded text itself (not just
                # metadata) so short/table-like chunks (e.g. a project task
                # list) stay semantically tied to what page they're from —
                # otherwise a query like "project details" can be outscored
                # by unrelated policy chunks that happen to share wording.
                embedded_text = f"{doc['title']}\n{chunk}"
                self.collection.upsert(
                    ids=[doc_id],
                    documents=[embedded_text],
                    metadatas=[{
                        "title": doc["title"],
                        "url": doc["url"],
                    }]
                )
                total += 1
        return total

    def _chunk(self, text, size=1200, overlap=150):
        text = " ".join(text.split())
        if not text:
            return []
        chunks, start = [], 0
        while start < len(text):
            end = min(len(text), start + size)
            chunks.append(text[start:end])
            if end == len(text):
                break
            start = max(0, end - overlap)
        return chunks

    def retrieve(self, question, n=8):
        if self.collection.count() == 0:
            return []
        result = self.collection.query(
            query_texts=[question],
            n_results=min(n, self.collection.count())
        )
        docs = result.get("documents", [[]])[0]
        metas = result.get("metadatas", [[]])[0]
        return list(zip(docs, metas))

    def answer(self, question):
        return run_rag_graph(self._graph, question)
