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
collection = chroma_client.get_or_create_collection(name="bidai", metadata={'hnsw:space': 'cosine'})
###### initialize ChromaDB #####


def get_file_hash(file_content):
    return hashlib.md5(file_content.encode()).hexdigest()


def load_text_files(folder_path):
    text_data = []
    for file_name in os.listdir(folder_path):
        if file_name.endswith(".txt"): 
            file_path = os.path.join(folder_path, file_name)
            with open(file_path, "r", encoding="utf-8") as file:
                content = file.read()
                file_hash = get_file_hash(content)  
                file_name_cleaned = file_name.rsplit(".txt", 1)[0]  
                text_data.append({"filename": file_name_cleaned, "content": content, "file_hash": file_hash})
    return text_data


def generate_embedding(text):
    response = openai.embeddings.create(model="text-embedding-3-small", input=[text])
    embedding = response.data[0].embedding
    return embedding


###### add sharing links to the metadata as well ######
def get_link_data():
    link_data = pd.read_excel(base_path + 'Preps/data/links.xlsx', engine='openpyxl')
    return link_data

def map_spreadsheet_data(data, filename):
    target_data = data.loc[data['Title'] == filename]
    
    return target_data['Topic'].iloc[0], target_data['Sub-topic'].iloc[0], target_data['POD'].iloc[0], target_data['Client'].iloc[0], target_data['Bid'].iloc[0],target_data['Sector'].iloc[0], target_data['Score'].iloc[0], target_data['Feedback notes'].iloc[0]
    
def save_to_chromadb():
    # get link mapping 
    df_link = get_link_data()
    df_link["Description"] = df_link["Description"].apply(lambda x: x.rsplit(".docx", 1)[0] if isinstance(x, str) else x)
    link_mapping = {desc.rsplit(".docx", 1)[0]: link for desc, link in zip(df_link["Description"], df_link["Link"])}

    # get data from response index
    ResponseIndexPath = base_path + "Preps/data/Response Index.xlsx" 
    df_spreadsheet = pd.read_excel(ResponseIndexPath, sheet_name="Response Index", skiprows=6)
    df_spreadsheet = df_spreadsheet.fillna("Unknown")


    ###### retrieve existing file hashes from database to avoid duplicates ######
    existing_metadata = collection.get(include=["metadatas"])
    existing_hashes = {meta["file_hash"] for meta in existing_metadata["metadatas"]} if existing_metadata["metadatas"] else set()
    ###### retrieve existing file hashes from database to avoid duplicates ######

    text_files = load_text_files(base_path + 'Preps/TextFiles')
    for file in text_files:
        if file["file_hash"] in existing_hashes:
            print(f"Skipping already processed file: {file['filename']}")
            continue 

        print(f"Processing file: {file['filename']}...")
        embedding = generate_embedding(file["content"])

        doc_link = link_mapping.get(file["filename"], None)
        topic, subtopic, pod, client, bid, sector, score, feedback = map_spreadsheet_data(df_spreadsheet, file['filename'])

        collection.add(
            ids=[file["filename"]],
            documents=[file["content"]],
            embeddings=[embedding], 
            metadatas=[{
                "filename": file["filename"],
                "file_hash": file["file_hash"],
                "sharing_link": doc_link,
                "topic": topic,
                "suptopic": subtopic,
                "pod": pod,
                "client": client,
                "bid": bid,
                "sector": sector,
                "score": score,
                "feedback": feedback
            }]
        )

    print(f"Successfully stored new files in ChromaDB.")


def query_chroma(query_text, top_k=5):
    query_embedding = generate_embedding(query_text)
    results = collection.query(query_embeddings=[query_embedding], n_results=top_k)
    print(results)

    for doc, meta in zip(results["documents"][0], results["metadatas"][0]):
        print(f"Found in {meta['filename']}:{doc[:500]}\n...")  


if __name__ == "__main__":   
    
    save_to_chromadb()

    query = 'Please demonstrate how you will work with the client team and end user to develop an effective and affordable robust design response to meet the Employer’s Requirements.'
    query_chroma(query)