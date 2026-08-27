"""
LangGraph-based answer pipeline with a query-rewrite retry loop.

Plain retrieve -> generate misses questions phrased differently than the
indexed text (e.g. "Holiday list for August 2026" vs. a PDF titled
"HOLIDAY LIST 2026" with a plain date table). This graph adds one retry:
if the first generation says the info wasn't found, an LLM rewrites the
query into terms closer to how PMS content is actually worded, then
retrieval + generation run again.

    retrieve -> generate -> [not found? -> rewrite -> retrieve -> generate] -> END
"""
from typing import TypedDict, List, Tuple, Any
from langgraph.graph import StateGraph, END
from backend.config import settings

MAX_RETRIES = 1
_NOT_FOUND_MARKERS = (
    "not found",
    "don't have any indexed",
    "no llm api key",
)


class RAGState(TypedDict):
    question: str            # current query used for retrieval (may be rewritten)
    original_question: str   # what the user actually asked; always shown to the LLM
    retries: int
    hits: List[Tuple[str, dict]]
    answer: str
    sources: List[str]


def build_rag_graph(rag_engine):
    def retrieve_node(state: RAGState) -> dict:
        hits = rag_engine.retrieve(state["question"])
        return {"hits": hits}

    def generate_node(state: RAGState) -> dict:
        hits = state["hits"]
        if not hits:
            return {
                "answer": (
                    "I don't have any indexed PMS policy content yet. "
                    "Please click **Sync PMS Policies** first."
                ),
                "sources": [],
            }

        context = "\n\n".join(
            f'SOURCE: {m.get("title")} ({m.get("url")})\n{d}' for d, m in hits
        )
        sources = list(dict.fromkeys(m.get("title", "PMS") for _, m in hits))

        if not rag_engine.llm:
            return {
                "answer": (
                    "I found relevant policy content, but no LLM API key is configured.\n\n"
                    "Relevant content:\n\n" + context[:5000]
                ),
                "sources": sources,
            }

        prompt = f"""
You are an internal employee policy assistant.
Answer ONLY from the supplied context.
If the answer is not present, say that the policy information was not found.
Do not invent HR rules, dates, benefits, approvals, or exceptions.
Keep the answer concise and practical.

CONTEXT:
{context}

QUESTION:
{state["original_question"]}
"""
        response = rag_engine.llm.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[
                {"role": "system", "content": "You answer using retrieved company policy context."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
        )
        return {"answer": response.choices[0].message.content, "sources": sources}

    def rewrite_node(state: RAGState) -> dict:
        prompt = f"""Rewrite the following employee-policy question into a short
keyword-style search query more likely to match internal PMS documents
(policy PDFs, dashboards, reports). Expand abbreviations, drop filler
words, keep it factual. Return ONLY the rewritten query, nothing else.

Original question: {state["original_question"]}"""
        response = rag_engine.llm.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        rewritten = (response.choices[0].message.content or "").strip()
        return {
            "question": rewritten or state["original_question"],
            "retries": state["retries"] + 1,
        }

    def should_retry(state: RAGState) -> str:
        if not rag_engine.llm or state["retries"] >= MAX_RETRIES:
            return "end"
        answer_lower = state["answer"].lower()
        if any(marker in answer_lower for marker in _NOT_FOUND_MARKERS):
            return "rewrite"
        return "end"

    graph = StateGraph(RAGState)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("generate", generate_node)
    graph.add_node("rewrite", rewrite_node)

    graph.set_entry_point("retrieve")
    graph.add_edge("retrieve", "generate")
    graph.add_conditional_edges("generate", should_retry, {"rewrite": "rewrite", "end": END})
    graph.add_edge("rewrite", "retrieve")

    return graph.compile()


def run_rag_graph(compiled_graph, question: str) -> Tuple[str, List[str]]:
    final_state: Any = compiled_graph.invoke({
        "question": question,
        "original_question": question,
        "retries": 0,
        "hits": [],
        "answer": "",
        "sources": [],
    })
    return final_state["answer"], final_state["sources"]
