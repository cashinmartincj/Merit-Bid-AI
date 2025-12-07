from neo4j import GraphDatabase
import pandas as pd
import os
from dotenv import load_dotenv

load_dotenv()

URI = os.getenv("NEO4J_URI")
USERNAME = os.getenv("NEO4J_USERNAME")
PASSWORD = os.getenv("NEO4J_PASSWORD")
AUTH = (USERNAME, PASSWORD)

base_path = os.getenv('BASE_PATH')

ResponseIndexPath = base_path+ "Preps/data/Response Index.xlsx" 
link_path = base_path+ "Preps/data/links.xlsx"
df = pd.read_excel(ResponseIndexPath, sheet_name="Response Index", skiprows=6)
df = df.fillna("Unknown")

df_link = pd.read_excel(link_path)


driver = GraphDatabase.driver(URI, auth=AUTH)

def get_link(title):
    title = title + '.docx'
    
    result = df_link[(df_link['Description'] == title)]
    
    if not result.empty:
        return result['Link'].iloc[0]  
    else:
        return None  


def create_knowledge_graph(tx, title, topic, sub_topic, pod, question, client, bid, sector, score, feedback, link):
    tx.run("""
    // Document node properties
    MERGE (d:Document {name: $title})
    ON CREATE SET d.title = $title, d.question = $question, d.feedback = $feedback, d.link = $link, d.score = $score
    ON MATCH SET d.title = COALESCE(d.title, $title),
                 d.question = COALESCE(d.question, $question),
                 d.feedback = COALESCE(d.feedback, $feedback),
                 d.link = COALESCE(d.link, $link),
                 d.score = COALESCE(d.score, $score)

    // Other node types
    MERGE (tp:Topic {name: $topic})
    MERGE (st:SubTopic {name: $sub_topic})
    MERGE (p:POD {name: $pod})
    MERGE (c:Client {name: $client})
    MERGE (b:Bid {name: $bid})
    MERGE (s:Sector {name: $sector})

    // Create relationships
    MERGE (d)-[:BELONGS_TO_SUBTOPIC]->(st)
    MERGE (d)-[:BELONGS_TO_TOPIC]->(tp)
    MERGE (tp)-[:HAS_SUBTOPIC]->(st)
    MERGE (d)-[:ASSOCIATED_WITH_POD]->(p)
    MERGE (d)-[:CLIENT_RELATED_TO]->(c)
    MERGE (d)-[:BID_ASSOCIATED_WITH]->(b)
    MERGE (d)-[:OPERATES_IN_SECTOR]->(s)
    """,
    title=title, topic=topic, sub_topic=sub_topic, pod=pod, question=question,
    client=client, bid=bid, sector=sector, score=score, feedback=feedback, link=link)


if __name__ == "__main__":
    with driver.session() as session:
        try:
            for index, row in df.iterrows():
                session.execute_write(create_knowledge_graph, 
                    row['Title'] if 'Title' in df.columns and pd.notna(row['Title']) else "Unknown Title",
                    row['Topic'] if 'Topic' in df.columns and pd.notna(row['Topic']) else "Unknown Topic",
                    row['Sub-topic'] if 'Sub-topic' in df.columns and pd.notna(row['Sub-topic']) else "Unknown Topic",
                    row['POD'] if 'POD' in df.columns and pd.notna(row['POD']) else "Unknown POD",
                    row['Question'] if 'Question' in df.columns and pd.notna(row['Question']) else "",
                    row['Client'] if 'Client' in df.columns and pd.notna(row['Client']) else "Unknown Client",
                    row['Bid'] if 'Bid' in df.columns and pd.notna(row['Bid']) else "Unknown Bid",
                    row['Sector'] if 'Sector' in df.columns and pd.notna(row['Sector']) else "Unknown Sector",
                    row['Score'] if 'Score' in df.columns and pd.notna(row['Score']) else "Unknown Score",
                    row['Feedback notes'] if 'Feedback notes' in df.columns and pd.notna(row['Feedback notes']) else "",
                    get_link(row['Title'])
                )
            print("Knowledge graph successfully created!")
        finally:
            driver.close()