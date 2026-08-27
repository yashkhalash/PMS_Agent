"""
LangGraph context-preparation pipeline.

Generation happens outside the graph (in RAGEngine.stream_answer) because
it needs to stream token-by-token to the UI. This graph is only
responsible for turning (question, chat history) into the right set of
retrieved chunks:

    condense (memory) -> retrieve -> [empty? -> rewrite -> retrieve] -> END

- condense: if there's prior conversation, rewrite a follow-up like
  "what about CL?" into a standalone question ("how many CL remain for
  Yash Khalash") using the chat history, so retrieval isn't blind to
  context the user already gave.
- rewrite: if retrieval comes back empty, ask the LLM to restate the
  question in terms closer to how PMS content is actually worded
  (e.g. "holiday list for August 2026" -> "HOLIDAY LIST 2026"), then
  retry retrieval once.
"""
from typing import TypedDict, List, Tuple, Dict, Any
from langgraph.graph import StateGraph, END
from backend.config import settings

MAX_RETRIES = 1
HISTORY_TURNS = 6  # messages (not exchanges) fed into condensing


class ContextState(TypedDict):
    question: str            # current retrieval query (may be condensed/rewritten)
    original_question: str   # verbatim user question
    history: List[Dict[str, str]]
    retries: int
    hits: List[Tuple[str, dict]]


def build_context_graph(rag_engine):
    def condense_node(state: ContextState) -> dict:
        history = state["history"]
        if not history or not rag_engine.llm:
            return {"question": state["original_question"]}

        transcript = "\n".join(
            f'{h["role"]}: {h["content"]}' for h in history[-HISTORY_TURNS:]
        )
        prompt = f"""Given the conversation so far and a follow-up question, rewrite
the follow-up as a standalone question that includes any context it
implicitly relies on. If the follow-up is already standalone, return it
unchanged. Return ONLY the rewritten question, nothing else.

CONVERSATION SO FAR:
{transcript}

FOLLOW-UP QUESTION:
{state["original_question"]}

STANDALONE QUESTION:"""
        response = rag_engine.llm.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
        )
        standalone = (response.choices[0].message.content or "").strip()
        return {"question": standalone or state["original_question"]}

    def retrieve_node(state: ContextState) -> dict:
        hits = rag_engine.retrieve(state["question"])
        return {"hits": hits}

    def rewrite_node(state: ContextState) -> dict:
        prompt = f"""Rewrite the following question into a short keyword-style search
query more likely to match internal PMS documents (policy PDFs,
dashboards, reports). Expand abbreviations, drop filler words. Return
ONLY the rewritten query.

Question: {state["question"]}"""
        response = rag_engine.llm.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
        )
        rewritten = (response.choices[0].message.content or "").strip()
        return {
            "question": rewritten or state["question"],
            "retries": state["retries"] + 1,
        }

    def should_retry(state: ContextState) -> str:
        if not rag_engine.llm or state["retries"] >= MAX_RETRIES:
            return "end"
        return "end" if state["hits"] else "rewrite"

    graph = StateGraph(ContextState)
    graph.add_node("condense", condense_node)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("rewrite", rewrite_node)

    graph.set_entry_point("condense")
    graph.add_edge("condense", "retrieve")
    graph.add_conditional_edges("retrieve", should_retry, {"rewrite": "rewrite", "end": END})
    graph.add_edge("rewrite", "retrieve")

    return graph.compile()


def run_context_graph(
    compiled_graph, question: str, history: List[Dict[str, str]]
) -> Tuple[List[Tuple[str, dict]], str]:
    """Returns (hits, standalone_question_used_for_retrieval)."""
    final_state: Any = compiled_graph.invoke({
        "question": question,
        "original_question": question,
        "history": history,
        "retries": 0,
        "hits": [],
    })
    return final_state["hits"], final_state["question"]
