import os
import openai
import chromadb
import hashlib
import pandas as pd
from dotenv import load_dotenv

load_dotenv()

###### get env variables ######
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
openai.api_key = OPENAI_API_KEY
chromadb_path = os.getenv('DB_PATH')
base_path = os.getenv('BASE_PATH')
###### get env variables ######

###### initialize ChromaDB #####
chroma_client = chromadb.PersistentClient(path=chromadb_path)
collection = chroma_client.get_or_create_collection(
    name="bidai",
    metadata={'hnsw:space': 'cosine'}
)
###### initialize ChromaDB #####

def get_file_hash(file_content: str) -> str:
    return hashlib.md5(file_content.encode()).hexdigest()

def load_text_files(folder_path: str):
    text_data = []
    for file_name in os.listdir(folder_path):
        if file_name.endswith(".txt"):
            file_path = os.path.join(folder_path, file_name)
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
            file_hash = get_file_hash(content)
            name = file_name.rsplit(".txt", 1)[0]
            text_data.append({
                "filename": name,
                "content": content,
                "file_hash": file_hash
            })
    return text_data

def chunk_text(text: str, chunk_size: int = 1024, overlap: int = 128):
    """
    Split `text` into chunks of up to `chunk_size` characters,
    with `overlap` characters of overlap between consecutive chunks.
    """
    chunks = []
    start = 0
    text_len = len(text)
    step = chunk_size - overlap
    while start < text_len:
        end = min(start + chunk_size, text_len)
        chunks.append(text[start:end])
        start += step
    return chunks

def generate_embedding(text: str):
    response = openai.embeddings.create(
        model="text-embedding-3-small",
        input=[text]
    )
    return response.data[0].embedding

def get_link_data():
    link_data = pd.read_excel(base_path + 'Preps/data/links.xlsx', engine='openpyxl')
    return link_data

def map_spreadsheet_data(data: pd.DataFrame, filename: str):
    row = data.loc[data['Title'] == filename].iloc[0]
    return (
        row['Topic'],
        row['Sub-topic'],
        row['POD'],
        row['Client'],
        row['Bid'],
        row['Sector'],
        row['Score'],
        row['Feedback notes']
    )

def save_to_chromadb():
    # load link mappings
    df_link = get_link_data()
    df_link["Description"] = df_link["Description"].apply(
        lambda x: x.rsplit(".docx", 1)[0] if isinstance(x, str) else x
    )
    link_mapping = {
        desc: link for desc, link in zip(df_link["Description"], df_link["Link"])
    }

    # load response index spreadsheet
    ResponseIndexPath = base_path + 'Preps/data/Response Index.xlsx'
    df_spreadsheet = pd.read_excel(
        ResponseIndexPath,
        sheet_name="Response Index",
        skiprows=6
    ).fillna("Unknown")

    # fetch existing hashes to skip duplicates
    existing = collection.get(include=["metadatas"])
    existing_hashes = {
        meta["file_hash"]
        for meta in existing.get("metadatas", [])
    }

    text_files = load_text_files(base_path + 'Preps/TextFiles')
    for file in text_files:
        if file["file_hash"] in existing_hashes:
            print(f"Skipping already processed file: {file['filename']}")
            continue

        print(f"Processing file: {file['filename']}…")
        chunks = chunk_text(file["content"], chunk_size=1024, overlap=128)
        embeddings = [generate_embedding(c) for c in chunks]

        # common metadata for this file
        doc_link = link_mapping.get(file["filename"])
        topic, subtopic, pod, client, bid, sector, score, feedback = map_spreadsheet_data(
            df_spreadsheet, file['filename']
        )

        # prepare lists for batch insert
        ids = [f"{file['filename']}_chunk_{i}" for i in range(len(chunks))]
        documents = chunks
        metadatas = []
        for i in range(len(chunks)):
            metadatas.append({
                "filename": file["filename"],
                "chunk_index": i,
                "file_hash": file["file_hash"],
                "sharing_link": doc_link,
                "topic": topic,
                "subtopic": subtopic,
                "pod": pod,
                "client": client,
                "bid": bid,
                "sector": sector,
                "score": score,
                "feedback": feedback
            })

        collection.add(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas
        )

    print("Successfully stored new file chunks in ChromaDB.")

def query_chroma(query_text: str, top_k: int = 5):
    # embed the query
    query_emb = generate_embedding(query_text)
    results = collection.query(
        query_embeddings=[query_emb],
        n_results=top_k
    )
    # print results
    for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
        fname = meta["filename"]
        idx = meta["chunk_index"]
        snippet = doc[:200].replace("\n", " ")
        print(f"[{fname} | chunk {idx}]: {snippet}…\n")

if __name__ == "__main__":
    save_to_chromadb()

    query = (
        "Please demonstrate how you will work with the client team "
        "and end user to develop an effective and affordable robust design "
        "response to meet the Employer’s Requirements."
    )
    query_chroma(query)
