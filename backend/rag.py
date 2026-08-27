from pathlib import Path
import chromadb
from openai import OpenAI
from backend.config import Settings, load_settings
from backend.graph import build_context_graph, run_context_graph

SYSTEM_PROMPT = "You answer using retrieved company policy context."
ANSWER_INSTRUCTIONS = """You are an internal employee policy assistant.
Answer ONLY from the supplied context.
If the answer is not present, say that the policy information was not found.
Do not invent HR rules, dates, benefits, approvals, or exceptions.
Keep the answer concise and practical. Use the conversation history only to
understand what the user means (e.g. follow-ups) — never as a source of
policy facts."""

class RAGEngine:
    def __init__(self, cfg: Settings | None = None):
        self.cfg = cfg or load_settings()
        self.llm_model = self.cfg.LLM_MODEL
        Path(self.cfg.CHROMA_PATH).mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=self.cfg.CHROMA_PATH)
        self.collection = self.client.get_or_create_collection(
            name=self.cfg.COLLECTION_NAME
        )
        self.llm = OpenAI(
            api_key=self.cfg.LLM_API_KEY,
            base_url=self.cfg.LLM_BASE_URL or None
        ) if self.cfg.LLM_API_KEY else None
        # condense (memory-aware) -> retrieve -> retry-on-empty.
        # See backend/graph.py. Generation happens outside the graph so it
        # can stream token-by-token to the UI.
        self._context_graph = build_context_graph(self)

    def count(self):
        return self.collection.count()

    def clear(self):
        self.client.delete_collection(self.cfg.COLLECTION_NAME)
        self.collection = self.client.get_or_create_collection(
            name=self.cfg.COLLECTION_NAME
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

    def stream_answer(self, question, history=None):
        """
        Returns (chunk_generator, sources). Sources are known up front
        (retrieval finishes before generation starts), so callers can show
        them without waiting for the stream to finish.
        history: list of {"role": "user"|"assistant", "content": str},
        most-recent-last, NOT including the current question.
        """
        history = history or []
        hits, _ = run_context_graph(self._context_graph, question, history)

        if not hits:
            def _empty():
                yield (
                    "I don't have any indexed PMS policy content yet. "
                    "Please click **Sync PMS Policies** first."
                )
            return _empty(), []

        context = "\n\n".join(
            f'SOURCE: {m.get("title")} ({m.get("url")})\n{d}' for d, m in hits
        )
        sources = list(dict.fromkeys(m.get("title", "PMS") for _, m in hits))

        if not self.llm:
            def _no_llm():
                yield (
                    "I found relevant policy content, but no LLM API key is configured.\n\n"
                    "Relevant content:\n\n" + context[:5000]
                )
            return _no_llm(), sources

        user_prompt = f"""{ANSWER_INSTRUCTIONS}

CONTEXT:
{context}

QUESTION:
{question}
"""
        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages.extend(history[-6:])  # short-term memory, capped
        messages.append({"role": "user", "content": user_prompt})

        stream = self.llm.chat.completions.create(
            model=self.llm_model,
            messages=messages,
            temperature=0.1,
            stream=True,
        )

        def _chunks():
            for event in stream:
                delta = event.choices[0].delta.content
                if delta:
                    yield delta

        return _chunks(), sources

    def answer(self, question, history=None):
        """Non-streaming convenience wrapper (used by scripts/tests)."""
        chunks, sources = self.stream_answer(question, history)
        return "".join(chunks), sources
