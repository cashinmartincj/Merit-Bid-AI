import os
from langchain_neo4j import Neo4jGraph
from dotenv import load_dotenv
from prompts import CYPHER_GENERATION_PROMPT, GRAPH_CHUNK_PROMPT
import re
import difflib
from azure_openai_info import azure_openai_response

load_dotenv()


####### neo4j information #######
NEO4J_URI = os.getenv('NEO4J_URI')
NEO4J_USERNAME = os.getenv('NEO4J_USERNAME')
NEO4J_PASSWORD = os.getenv('NEO4J_PASSWORD')

os.environ["NEO4J_URI"]=NEO4J_URI
os.environ["NEO4J_USERNAME"]=NEO4J_USERNAME
os.environ["NEO4J_PASSWORD"]=NEO4J_PASSWORD
####### neo4j information #######


graph=Neo4jGraph(
    url=NEO4J_URI,
    username=NEO4J_USERNAME,
    password=NEO4J_PASSWORD,
)

graph_schema = graph.get_schema


####### get all the node labels #######
query = "MATCH (a) RETURN labels(a) AS labels, a AS data"
result = graph.query(query)

nodes = []
for record in result:
    name = record['data'].get('name')
    node_type = record['labels'][0] if record['labels'] else None
    nodes.append({'name': name, 'type': node_type})
####### get all the node labels #######

###### get answer for each chunk ######
def get_gpt_answer_graph(query, context_chunk):
    context_str = str(context_chunk)
    messages = [
        {"role": "system", "content": GRAPH_CHUNK_PROMPT},
        {"role": "user", "content": f"Context:\n{context_str}\n\nQuestion:\n{query}\n\nAnswer:"}
    ]
    
    response, _ = azure_openai_response(messages)
    return response
###### get answer for each chunk ######

###### merge chunk answers ######
def merge_chunk_answers(chunk_answers, question, current_response_id):
    combined_text_raw = "\n\n".join(chunk_answers)
    combined_text = combined_text_raw.replace("{", "{{").replace("}", "}}")
    merge_prompt = (
        "You are a concise assistant. Produce only the content requested. Do not add offers, follow-up questions, suggestions for next steps, calls-to-action, salesy language, or meta commentary. End the reply immediately after the requested content. No extra sentences, no closing lines. The following are partial answers extracted from different "
        "chunks of a larger bid library, each listing matching documents that are relevant to the user query: '{query}'. "
        "The context provided is a list of documents in JSON format. Each document includes:\n"
        "- title, link, score (this score measures the document's quality, not its relevance)\n"
        "- Other metadata fields such as BELONGS_TO_TOPIC, OPERATES_IN_SECTOR, CLIENT_RELATED_TO, BID_ASSOCIATED_WITH, ASSOCIATED_WITH_POD, etc.\n\n"
        "Each document is represented exactly in this format. For example:\n"
        "{{'title': '2024_001', 'score': 'High (80-100%)', 'link': 'https://merituk.sharepoint.com/:w:/g/Knowledge%20Management/Knowledge%20Base/ETl673GYdahPmg3E2WX48sUBR7ZU1p3aGcOGCZcv-a-nwg', 'OPERATES_IN_SECTOR': ['Healthcare'], 'BID_ASSOCIATED_WITH': ['Clacton Hospital - Design & Build'], 'CLIENT_RELATED_TO': ['NHS East Suffolk and North Essex'], 'ASSOCIATED_WITH_POD': ['FLEXI'], 'BELONGS_TO_TOPIC': ['Programme']}}\n\n"
        "Based on the provided partial answers and the original user query, please merge them into one final, comprehensive response. You must make use of all the partial answers, meaning that if one or many of the chunks have no found documents doesn't actually mean no found documents when there's only one chunck has found documents."
        "For queries with multiple keywords, ensure that only documents containing ALL specified keywords (using AND logic) are returned. "
        "Please do not match with closely related or synonymous fields. "
        "Do not invent any information that is not present in the partial answers.\n\n"
        "Partial Answers:\n{combined_text}\n\n"
        "Final Answer:\n"
        "First, provide a precise, professional, and consistent summary that captures the key insights from the partial answers. Please do not mention any chunk, partial or final answers in your response, just a direct response to the user query please. "
        "Then, below your summary, provide a complete, ordered list of all matching documents. Each list item must be numbered and formatted as follows, with the document title as a clickable hyperlink:\n"
        "[Document Title](Document URL) – Score\n"
        "For example:\n"
        "1. [2024_003](Document URL) – High (80-100%)\n"
        "2. [2024_005](Document URL) – High (80-100%)\n\n"
        "Sorting instructions:\n"
        "- You must sort documents by score using the following hierarchy: 'High' (80–100%), 'Moderate' (50–79%), 'Low' (0–49%), and 'Unknown'. Items in the 'High' category should appear first, followed by 'Moderate', then 'Low', and finally 'Unknown'.\n"
        "Do not include code blocks, JSON, tables, or any extra formatting in your response. \n"
        "Please note that DO NOT list the matching documents if the question is about overview of comparision of documents."
    ).format(query=question, combined_text=combined_text)
    
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": merge_prompt}
    ]

    response, id = azure_openai_response(messages, current_response_id)
    return response, id
###### merge chunk answers ######

###### process the raw graph context in a tidy format ######
def process(context):
    docs = []
    for record in context:
        doc_props = record["docProperties"]
        relationships = record["relationships"]
        doc = {
            "title": doc_props.get("title"),
            "score": doc_props.get("score"),
            "link": doc_props.get("link"),
            "feedback": doc_props.get("feedback")
        }
        for rel in relationships:
            rel_type = rel["relType"]
            connected_names = rel["names"]
            if rel_type:
                doc[rel_type] = connected_names
        docs.append(doc)
    return docs
###### process the raw graph context in a tidy format ######

def chunk_context(context, chunk_size):
    return [context[i:i+chunk_size] for i in range(0, len(context), chunk_size)]

###### get entire graph info ######
def get_graph_info():
    query = """
    MATCH (d:Document)
    OPTIONAL MATCH (d)-[r]->(n)
    WITH d, type(r) AS relType, collect(DISTINCT n.name) AS connectedNames
    WITH d, collect({relType: relType, names: connectedNames}) AS relationships
    RETURN properties(d) AS docProperties, relationships
    """
    graph_info = graph.query(query)
    return graph_info
###### get entire graph info ######

###### final sorting of document list in ai answer ######
def sort_score_in_answer(final_answer: str) -> str:
    list_pattern = re.compile(r'((?:^\s*\d+\..*(?:\n|$))+)', re.MULTILINE)
    match = list_pattern.search(final_answer)
    if not match:
        return final_answer
    
    list_block = match.group(1)
    trailing_newline = "\n" if list_block.endswith("\n") else ""
    items_with_indent = re.findall(r'^(\s*)\d+\.\s*(.*)$', list_block, re.MULTILINE)
    if not items_with_indent:
        return final_answer
    
    indent = items_with_indent[0][0]
    
    list_items = [item for (_, item) in items_with_indent]
    
    score_order = {
        "High": 3,
        "Moderate": 2,
        "Low": 1,
        "Unknown": 0
    }
    
    def get_score_value(item: str) -> int:
        for key, value in score_order.items():
            if key in item:
                return value
        return -1
    
    sorted_items = sorted(list_items, key=get_score_value, reverse=True)
    
    sorted_list_lines = [f"{indent}{i}. {item}" for i, item in enumerate(sorted_items, start=1)]
    sorted_list_block = "".join(sorted_list_lines) + trailing_newline
    
    new_final_answer = final_answer[:match.start()] + sorted_list_block + final_answer[match.end():]
    return new_final_answer
###### final sorting of document list in ai answer ######

###### get final response from graph ######
def get_response_from_graph(question, chunk_size=5, current_response_id=None):
    question = map_and_replace_user_phrases(question)
    graph_info = get_graph_info()
    context = process(graph_info)
    context = rerank_by_score(context)
    context_chunks = chunk_context(context, chunk_size)
    partial_answers = []
    
    for chunk in context_chunks:
        answer = get_gpt_answer_graph(question, chunk)
        partial_answers.append(answer)
    
    # print('partial answer: ')
    # print(partial_answers)
    final_answer, id = merge_chunk_answers(partial_answers, question, current_response_id)
    final_answer = sort_score_in_answer(final_answer)
    
    #print('final answer:')
    return final_answer, id
###### get final response from graph ######


# def get_response_from_graph(question, chunk_size=10):
#     question = map_and_replace_user_phrases(question)
#     graph_info = get_graph_info()
#     context = process(graph_info)
#     context = rerank_by_score(context)
#     context_chunks = chunk_context(context, chunk_size)
#     partial_answers = []
#     for chunk in context_chunks:
#         answer = get_gpt_answer_graph(question, chunk)
#         partial_answers.append(answer)
    
#     final_answer = merge_chunk_answers(partial_answers, question)
#     print('final answer:')
#     print(final_answer)
#     return final_answer

####### process user input to map node type in the kg #######
def map_and_replace_user_phrases(user_input, cutoff=0.8):
    kg_nodes_normalized = {
        re.sub(r'\W+', ' ', node['name'].lower()).strip(): node
        for node in nodes
    }

    user_input_normalized = re.sub(r'\W+', ' ', user_input.lower()).strip()
    user_input_words = user_input_normalized.split()
    possible_phrases = []

    max_node_word_len = max(len(name.split()) for name in kg_nodes_normalized.keys())

    for n in range(1, max_node_word_len + 1):
        for i in range(len(user_input_words) - n + 1):
            phrase = ' '.join(user_input_words[i:i + n])
            possible_phrases.append(phrase)

    phrase_to_node_mapping = {}
    for phrase in possible_phrases:
        matches = difflib.get_close_matches(phrase, kg_nodes_normalized.keys(), n=1, cutoff=cutoff)
        if matches:
            matched_node_dict = kg_nodes_normalized[matches[0]]
            phrase_to_node_mapping[phrase] = matched_node_dict

    refined_input = user_input
    sorted_phrases = sorted(phrase_to_node_mapping.keys(), key=len, reverse=True)

    for phrase in sorted_phrases:
        pattern = re.compile(r'\b' + re.escape(phrase) + r'\b', flags=re.IGNORECASE)
        node = phrase_to_node_mapping[phrase]
        replacement = f"{node['name']} ({node['type']})"
        refined_input = pattern.sub(replacement, refined_input)

    final = refined_input
    return final
####### process user input to map node type in the kg #######


####### rank results by score #######
def rerank_by_score(results):
    score_order = {
        'High (80-100%)': 1,
        'Moderate (50-79%)': 2,
        'Low (0-49%)': 3,
        'Unknown': 4
    }

    def get_score_rank(item):
        score = item.get('score', 'Unknown')
        return score_order.get(score, 5)

    ranked_results = sorted(results, key=get_score_rank)
    return ranked_results
####### rank results by score #######



# if __name__ == "__main__":   
#     # response = chain.invoke("Which documents are related to Methodology, Healthcare, Clacton Hospital - Design & Build, and scored High (80-100%) for NHS East Suffolk and North Essex?")
    
#     question = "How many documents using FLEXI pod?"
#     context = get_response(question)
#     answer = get_gpt_answer_graph(query, context)
    
#     # filtered_response = [
#     #     { 
#     #         "title": item.get('d', {}).get('title'), 
#     #         "link": item.get('d', {}).get('link') 
#     #     }
#     #     for item in response['result']
#     # ]

#     print(answer)





