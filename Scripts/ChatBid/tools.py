from ChatBid.query_kg import get_response_from_graph
from ChatBid.query_chromadb import query_chromadb_langchain, get_gpt_answer_semantic
from ClientDocumentReview.client_document_analysis import doc_qa_gpt

TOOLS = {
    "vector_search": {
        "fn": lambda question, **_: query_chromadb_langchain(question),
        "desc": "Semantic search over internal documents; returns context chunks."
    },
    "graph_search": {
        "fn": lambda question, **_: get_response_from_graph(question)[0],  # return text/answer
        "desc": "Query the knowledge graph; returns structured or textual answer."
    },
    "doc_qa": {
        "fn": lambda question, doc_text=None, **_: doc_qa_gpt(question, doc_text, None)[0],
        "desc": "Answer question using provided document text."
    },
    "semantic_answer": {
        "fn": lambda question, context=None, **_: get_gpt_answer_semantic(question, context or "", None)[0],
        "desc": "LLM synthesis over provided context."
    }
}
