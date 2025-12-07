import os
from openai import OpenAI
from dotenv import load_dotenv
from docx import Document
import pandas as pd 
from PyPDF2 import PdfReader
from prompts import document_analysis_prompt
from ClientDocumentReview.cat_retrieval import extract_responsible_people
import ast
import re
from azure_openai_info import azure_openai_response


load_dotenv()


####### process document links #######
base_path = os.getenv('BASE_PATH')
link_data = pd.read_excel(base_path + 'data_files/SharingLinks.xlsx', engine='openpyxl')
def process_link():
    data = link_data[['Description', 'Link']]
    data.rename(columns={'Description': 'Name'}, inplace=True)
    link_map = dict(zip(data["Name"], data["Link"]))
    return link_map 
####### process document links #######


####### clean gpt output for python process #######
def clean_python_list_literal(text: str) -> str:
    text = re.sub(r"```(?:python|json)?\s*", "", text)
    text = text.replace("```", "")

    m = re.search(r"\[.*?\]", text, re.DOTALL)
    if not m:
        raise ValueError(f"No list literal found in:\n{text}")
    return m.group(0)
####### clean gpt output for python process #######


####### final output from gpt #######
def get_gpt_answer(query, prompt):
    messages = [
        {
            "role": "system",
            "content": prompt
        },
        {
            "role": "user", "content": f"Question:\n{query}\n\nAnswer:"
        }
    ]

    response, _ = azure_openai_response(messages)
    return response
####### final output from gpt #######


####### get document categories from gpt #######
def get_cat_gpt_answer(cat_dict):
    system_prompt = (
        "You are a helpful assistant. You’ll be given a Python dictionary that maps "
        "document categories to lists of responsible people. Your job is to convert it "
        "into a human-readable, numbered list.\n\n"
        "Requirements:\n"
        "- Output only the numbered list, one item per line and leave a blank line between lines.\n"
        "- Each line should be “<number>. <Category> (<Person 1>, <Person 2>, …)”.\n"
        "- Preserve the order of categories as given.\n"
    )
    user_prompt = f"Here is the dictionary:\n```python\n{cat_dict!r}\n```\nPlease produce the numbered list."
    messages = [
        {"role": "system",  "content": system_prompt},
        {"role": "user",    "content": user_prompt}
    ]

    response, _ = azure_openai_response(messages)
    return response
####### get document categories from gpt #######

####### get document qa from gpt #######
def doc_qa_gpt(query, context, current_response_id=None):
    messages = [
        {
            "role": "system",
            "content": (
                "You are a helpful assistant that answers questions using only the provided context. "
                "If the answer cannot be found in the context, reply that you don't know."
            )
        },
        {
            "role": "user",
            "content": f"Context:\n{context}"
        },
        {
            "role": "user",
            "content": f"Question: {query}"
        }
    ]
    response, id = azure_openai_response(messages, current_response_id)
    return response, id
####### get document qa from gpt #######

####### get final answer including responsable people for all file formats #######
def get_answer_all_files(cat_list):
    answer_list = extract_responsible_people(cat_list)
    answer = get_cat_gpt_answer(answer_list)
    return answer
####### get final answer including responsable people for all file formats #######


def extract_word_text(file):
    doc = Document(file)
    document_text = '\n'.join(p.text for p in doc.paragraphs)
    return document_text

def word_file_analysis(question, file):
    text = extract_word_text(file)
    prompt = document_analysis_prompt
    query = f"the user query is: {question}, and the document text is: " + text
    cat_list_gpt = get_gpt_answer(query, prompt)
    literal = clean_python_list_literal(cat_list_gpt)
    cat_list = ast.literal_eval(literal)
    return cat_list


def extract_spreadsheet_text(file):
    df = pd.read_excel(file)
    parts = []
    for col in df.columns:
        vals = df[col].fillna("").astype(str).tolist()
        parts.append(f"{col}: " + " | ".join(vals))
    return "\n".join(parts)

def spreadsheet_analysis(question, file):
    text = extract_spreadsheet_text(file)
    prompt = document_analysis_prompt
    query = f"the user query is: {question}, and the document text is: " + text
    cat_list_gpt = get_gpt_answer(query, prompt)
    literal = clean_python_list_literal(cat_list_gpt)
    cat_list = ast.literal_eval(literal)
    return cat_list


def extract_pdf_text(file):
    reader = PdfReader(file)
    texts = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(texts)

def pdf_file_analysis(question, file):
    text = extract_pdf_text(file)
    prompt = document_analysis_prompt
    query = f"the user query is: {question}, and the document text is: " + text
    cat_list_gpt = get_gpt_answer(query, prompt)
    literal = clean_python_list_literal(cat_list_gpt)
    cat_list = ast.literal_eval(literal)
    return cat_list

