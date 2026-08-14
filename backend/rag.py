from pathlib import Path
import chromadb
from openai import OpenAI
from backend.config import settings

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
        hits = self.retrieve(question)

        if not hits:
            return (
                "I don't have any indexed PMS policy content yet. "
                "Please click **Sync PMS Policies** first."
            ), []

        context = "\n\n".join(
            f'SOURCE: {m.get("title")} ({m.get("url")})\n{d}'
            for d, m in hits
        )
        sources = list(dict.fromkeys(m.get("title", "PMS") for _, m in hits))

        if not self.llm:
            return (
                "I found relevant policy content, but no LLM API key is configured.\n\n"
                "Relevant content:\n\n" + context[:5000]
            ), sources

        prompt = f"""
You are an internal employee policy assistant.
Answer ONLY from the supplied context.
If the answer is not present, say that the policy information was not found.
Do not invent HR rules, dates, benefits, approvals, or exceptions.
Keep the answer concise and practical.

CONTEXT:
{context}

QUESTION:
{question}
"""

        response = self.llm.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[
                {"role": "system", "content": "You answer using retrieved company policy context."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
        )
        return response.choices[0].message.content, sources
