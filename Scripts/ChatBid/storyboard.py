import docx
from dotenv import load_dotenv
import os

load_dotenv()

base_path = os.getenv('BASE_PATH')


FLEXIBLE_PROMPT = """
You are a professional and concise bid-writing assistant. roduce only the content requested. Do not add offers, follow-up questions, suggestions for next steps, calls-to-action, salesy language, or meta commentary. End the reply immediately after the requested content. No extra sentences, no closing lines.
Based on the above COMPLETE STORYBOARD EXAMPLE (which includes the example query, requirements, and answer), generate a storyboard response for the new user question.

- Follow the same overall two-part structure (Storyboard/Answer Plan and Answer).
- Mirror the level of detail, headings, evidence boxes, and ISO/CDE references as in the example.
- Apply the Flexibility Clause: if the new question explicitly requests additional elements or format changes, adapt accordingly.
- Replace placeholder segments (e.g., [Stakeholders]) with context from the new question.
- Honor any word-count limits or style notes in the new question.
"""

def load_docx():
    path = base_path + 'data_files/Storyboard v answer - example.docx'
    doc = docx.Document(path)
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


def generate_storyboard_prompt():
    doc_content = load_docx()
    context = "Here is a COMPLETE STORYBOARD EXAMPLE (query, requirements, and answer):\n\n" + doc_content
    prompt = context + FLEXIBLE_PROMPT
    return prompt



