import os
from collections import defaultdict
from dotenv import load_dotenv
from langchain_chroma import Chroma
from prompts import SEMANTIC_PROMPT, SEMANTIC_PROMPT2
from azure_openai_info import azure_openai_response, azure_embedding_model

load_dotenv()
chroma_db_path   = os.getenv('DB_PATH')

#openai_api_key = os.getenv('OPENAI_API_KEY')


###### connect chromadb ######
vectorstore = Chroma(
    collection_name="bidai",
    embedding_function=azure_embedding_model,
    persist_directory=chroma_db_path
)
###### connect chromadb ######

###### query chromadb ######
def query_chromadb_langchain(
    query: str,
    top_k: int = 5,
    chunk_k: int = 50,
    threshold: float = 0.4,
):
    # retrieve chunk-level hits
    hits = vectorstore.similarity_search_with_relevance_scores(query, k=chunk_k)

    # group chunks by filename
    file_to_hits = defaultdict(list)
    for doc, score in hits:
        fn = doc.metadata["filename"]
        file_to_hits[fn].append((score, doc.page_content, doc.metadata))

    # filter chunks for each file
    file_snippets = []
    for fn, scored_chunks in file_to_hits.items():
        best_score = max(s for s, _, _ in scored_chunks)
        selected = [
            (s, content, meta)
            for s, content, meta in scored_chunks
            if s >= best_score * threshold
        ]
        merged_content = "\n\n".join(content for s, content, meta in selected)
        avg_score = sum(s for s, _, _ in selected) / len(selected)

        meta0 = selected[0][2]
        file_snippets.append({
            "filename": fn,
            "snippet": merged_content,
            "score": avg_score,
            "link": meta0.get("sharing_link"),
            "quality": meta0.get("score")
        })

    # pick the top_k files by average chunk score
    top_files = sorted(
        file_snippets,
        key=lambda x: x["score"],
        reverse=True
    )[:top_k]

    refined_results = []
    for entry in top_files:
        refined_results.append({
            "filename":       entry["filename"],
            "relevance_score": f"{entry['score']*100:.1f}%",
            "content":         entry["snippet"],
            "link":            entry["link"],
            "quality":         entry["quality"]
        })

    return refined_results
###### query chromadb ######

###### gpt answer based on provided context ######
def get_gpt_answer_semantic(query, context, current_response_id):
    messages = [
        {"role": "system", "content": SEMANTIC_PROMPT2},
        {
            "role": "user",
            "content": f"Context:\n{context}\n\nQuestion:\n{query}\n\nAnswer:"
        }
    ]

    response, id = azure_openai_response(messages, current_response_id)

    return response, id
###### gpt answer based on provided context ######

# if __name__ == "__main__":

#     question = "Outline what I need to include in a response about working on a live site?"

#     results = query_chromadb_langchain(question, top_k=5)
#     # print(results)

#     # for res in results:
#     #     print(f"{res['filename']} (Score: {res['relevance_score']})")
#     #     print(f"content: {res['content']}")