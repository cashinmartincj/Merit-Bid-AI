from collections import deque
from datetime import datetime

class Memory:
    def __init__(self, k=6):
        self.turns = deque(maxlen=k)
        self.summary = ""
        self.entities = set()
        self.last_tool_results = {}
        self.response_id = None
        self.docs = []                
        self.doc_session_active = False  

    def add_turn(self, user, assistant, tool_trace):
        self.turns.append({"user": user, "assistant": assistant})
        if tool_trace:
            for m in tool_trace:
                self.last_tool_results[m["name"]] = m["content"]
        self.summary = update_summary(self.summary, user, assistant)
        self.entities |= extract_entities(user + " " + assistant)

    def add_doc(self, name: str, text: str, max_chars: int = 200_000, max_docs: int = 5):
        if not isinstance(text, str):
            text = str(text or "")
        if len(text) > max_chars:
            text = text[:max_chars] + "…"
        self.docs.append({"name": name, "text": text, "added_at": datetime.utcnow().isoformat()})
        if len(self.docs) > max_docs:
            self.docs.pop(0)
        self.doc_session_active = True   

    def clear_doc_session(self):
        self.doc_session_active = False

def update_summary(prev, user, assistant):
    joined = (prev + "\n" + f"U:{user}\nA:{assistant}")[-4000:]
    return joined

def extract_entities(text):
    import re
    return set(re.findall(r"[A-Z][a-zA-Z]{2,}", text))
