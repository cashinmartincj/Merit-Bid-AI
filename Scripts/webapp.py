import os, zipfile
import datetime
from flask import Flask, request, jsonify, render_template, send_file
from ChatBid.query_kg import get_response_from_graph
from ChatBid.query_fusion import question_classification
from ChatBid.query_chromadb import query_chromadb_langchain, get_gpt_answer_semantic
from werkzeug.exceptions import ClientDisconnected
from io import BytesIO
from ClientDocumentReview.client_document_analysis import word_file_analysis, spreadsheet_analysis, pdf_file_analysis
from ClientDocumentReview.client_document_analysis import get_answer_all_files, process_link, doc_qa_gpt
from ClientDocumentReview.client_document_analysis import extract_word_text, extract_spreadsheet_text, extract_pdf_text
import tempfile
from werkzeug.utils import secure_filename
from ClientDocumentReview.ClientDocumentReviewOutput import ReviewOutput
from prompts import doc_cls_map
from DocumentRevision.revision_tracking_line_numbering_pdf import analyze_and_number, detailed_diffs, save_diffs_to_word
from DocumentRevision.PdfToExcel import extract_full_table_across_pages
from DocumentRevision.revision_tracking_table_pdf import compare_excels, generate_report

from uuid import uuid4
from ChatBid.tools import TOOLS
from ChatBid.planner import plan_and_act
from ChatBid.memory import Memory
from ChatBid.llm_azure import call_llm
import re
import uuid

SESSION_MEMORY = {}

def get_mem(session_id: str) -> Memory:
    if session_id not in SESSION_MEMORY:
        SESSION_MEMORY[session_id] = Memory()
    return SESSION_MEMORY[session_id]

def _get_session_id():
    sid = request.form.get('session_id')
    if not sid and (request.is_json and request.get_json(silent=True)):
        sid = request.get_json().get('session_id')
    if not sid:
        sid = request.cookies.get('chat_sid')
    if not sid:
        sid = str(uuid4())
    return sid

def _build_history(mem: Memory):
    h = []
    for t in list(mem.turns)[-4:]:
        h.append({"role": "user", "content": t["user"]})
        h.append({"role": "assistant", "content": t["assistant"]})
    return h

def _make_doc_tools(mem: Memory):
    tools_local = dict(TOOLS) 
    if not getattr(mem, "docs", None):
        return tools_local
    def doc_qa_session_fn(question, doc_name=None, doc_index=None, **_):
        if not mem.docs:
            return "No document in session."
        chosen = None
        if doc_index is not None:
            try:
                idx = int(doc_index)
                if -len(mem.docs) <= idx < len(mem.docs):
                    chosen = mem.docs[idx]
            except Exception:
                chosen = None
        if not chosen and doc_name:
            key = str(doc_name).lower()
            for d in reversed(mem.docs):
                if key in d["name"].lower():
                    chosen = d; break
        if not chosen:
            chosen = mem.docs[-1]  # latest
        return doc_qa_gpt(question, chosen["text"], None)[0]
    tools_local["doc_qa_session"] = {
        "fn": doc_qa_session_fn,
        "desc": "Answer using a previously uploaded session document (defaults to the latest).",
        "parameters": {
            "type": "object",
            "properties": {
                "question":  {"type": "string"},
                "doc_name":  {"type": "string"},
                "doc_index": {"type": "integer"}
            },
            "required": ["question"]
        }
    }
    return tools_local

def _looks_like_doc_followup(text: str, mem: Memory | None = None) -> bool:
    if not text:
        return False
    t = text.lower()

    phrases = [
        "rewrite", "re-write", "resummarise", "resummarize" "re-summarize", "uploaded document",
        "uploaded file", "uploaded report", "re-summarise"
    ]
    return any(p in t for p in phrases)

def _looks_like_vector_intent(text: str) -> bool:
    t = (text or "").lower()
    keywords = [
        "vector", "semantic search", "chroma", "chromadb",
        "retrieve from library", "search the library", "knowledge base",
        "kb", "embedding", "similar documents", "find documents"
    ]
    return any(k in t for k in keywords)

def _looks_like_graph_intent(text: str) -> bool:
    t = (text or "").lower()
    keywords = ["knowledge graph", "graph", "kg", "nodes", "edges", "relationships", "serch graph library", "show documents", "show related documents", "show relevant documents"]
    return any(k in t for k in keywords)


app = Flask(__name__)


#################### document revision #####################
# 1. get two input documents old and new versions from front end; 
# 2. return two excel sheets to front end user 
# 3. return a difference report
@app.route('/process-document', methods=['POST'])
def process_document():
    mode = request.form.get('mode')
    
    old_file = request.files.get('oldVersion')
    new_file = request.files.get('newVersion')
    if not old_file or not new_file:
        return jsonify({'error': 'Both Old Version and New Version files are required.'}), 400
    
    # save uploads to a temporary location
    temp_dir = tempfile.mkdtemp()
    old_path = os.path.join(temp_dir, secure_filename(old_file.filename))
    new_path = os.path.join(temp_dir, secure_filename(new_file.filename))
    old_file.save(old_path)
    new_file.save(new_path)
    try:
        if mode == 'line':
            old_doc, old_buf = analyze_and_number(old_path)
            new_doc, new_buf = analyze_and_number(new_path)
            dd = detailed_diffs(old_doc, new_doc)
            report_filename = 'revision_report.docx'
            report_path = os.path.join(temp_dir, report_filename)
            save_diffs_to_word(dd, filename=report_path)

            return send_file(
                report_path,
                as_attachment=True,
                download_name=report_filename
            )
        
        else:
            old_df = extract_full_table_across_pages(old_path)
            new_df = extract_full_table_across_pages(new_path)
            added, deleted, changes = compare_excels(old_df, new_df, 'Ref. No.')
            report_filename = 'revision_report_tables.docx'
            report_path = os.path.join(temp_dir, report_filename)
            report = generate_report(added, deleted, changes)
            report.save(report_path)
            
            return send_file(
                report_path,
                as_attachment=True,
                download_name=report_filename
            )
    except Exception as e:
        return jsonify({"Sorry, it didn't go well. Please try again."}), 500       
#################### document revision #####################

#################### document review #######################
@app.route('/process-folder', methods=['POST'])
def process_folder():
    link_data = process_link()
    tmpdir = tempfile.mkdtemp()
    for file_storage in request.files.getlist('files'):
        rel_path = file_storage.filename  
        out_path = os.path.join(tmpdir, rel_path)
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        file_storage.save(out_path)

    for root, odir, files in os.walk(tmpdir):
        for fname in files:
            if fname.startswith("~$"):
                continue
            fpath = os.path.join(root, fname)
            ext = os.path.splitext(fname)[1].lower()
            if ext in ('.doc', '.docx'):  # Word document
                cat_list = word_file_analysis('', fpath)
            elif ext in ('.xlsx', '.xls', '.xlsm'):  # spreadsheet
                cat_list = spreadsheet_analysis('', fpath)
            elif ext == '.pdf':  # pdf document  
                cat_list = pdf_file_analysis('', fpath)
            else:
                cat_list = []
            for cls in cat_list:
                if cls in doc_cls_map:
                    doc_cls_map[cls].append((fname, link_data.get(fname)))

    output_path = os.path.join(tmpdir, 'final_output.xlsx')

    ReviewOutput(doc_cls_map, output_path)

    return send_file(
        output_path,
        as_attachment=True,
        download_name=f"{os.path.basename(tmpdir)}_output.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
#################### document review #######################

def _get_prev_id():
    if request.is_json and request.get_json(silent=True):
        return request.get_json().get('prev_response_id')
    return request.form.get('prev_response_id') or request.args.get('prev_response_id')

######################## chat bid ##########################
def _clear_doc_session(mem):
    # ignore/clear any active document context
    mem.doc_session_active = False
    mem.active_doc_id = None
    mem.docs = []

def _start_doc_session(mem, name, text, summary=None, metadata=None):
    mem.docs = []
    mem.doc_session_active = True
    doc_id = str(uuid.uuid4())
    mem.docs.append({
        "id": doc_id,
        "name": name,
        "text": text,
        "summary": summary,
        "metadata": metadata or {},
    })
    mem.active_doc_id = doc_id
    return doc_id

@app.route('/process', methods=['POST'])
def process():
    current_response_id = _get_prev_id()
    question = (request.form.get('question')
                if not (request.is_json and request.get_json(silent=True))
                else request.get_json().get('question'))
    uploaded_file = request.files.get('document')

    # stable session id + memory (kept for non-upload flows)
    session_id = _get_session_id()
    mem = get_mem(session_id)

    def bump(new_id):
        nonlocal current_response_id
        if new_id:
            current_response_id = new_id

    if uploaded_file and uploaded_file.filename:
        file_bytes = uploaded_file.read()
        ext = os.path.splitext(uploaded_file.filename)[1].lower()
        file = BytesIO(file_bytes)

        if not question:
            if ext in ('.doc', '.docx'):
                cat_list = word_file_analysis(None, file)
                file.seek(0)
                doc_text = extract_word_text(file)
            elif ext in ('.xlsx', '.xls', '.xlsm'):
                cat_list = spreadsheet_analysis(None, file)
                file.seek(0)
                doc_text = extract_spreadsheet_text(file)
            elif ext == '.pdf':
                cat_list = pdf_file_analysis(None, file)
                file.seek(0)
                doc_text = extract_pdf_text(file)
            else:
                resp = jsonify({'answer': 'Unsupported file. Upload Word, PDF, or Excel.',
                                'response_id': current_response_id})
                resp.set_cookie('chat_sid', session_id, samesite='Lax')
                return resp

            ai_answer = get_answer_all_files(cat_list)

            _start_doc_session(
                mem=mem,
                name=uploaded_file.filename,
                text=doc_text,
                summary=ai_answer,
                metadata={"ext": ext}
            )
            mem.response_id = current_response_id

            resp = jsonify({'answer': ai_answer, 'response_id': current_response_id})
            resp.set_cookie('chat_sid', session_id, samesite='Lax')
            return resp


        if ext in ('.doc', '.docx'):
            doc_text = extract_word_text(file)
        elif ext in ('.xlsx', '.xls', '.xlsm'):
            doc_text = extract_spreadsheet_text(file)
        elif ext == '.pdf':
            doc_text = extract_pdf_text(file)
        else:
            resp = jsonify({'answer': 'Unsupported file. Upload Word, PDF, or Excel.',
                            'response_id': current_response_id})
            resp.set_cookie('chat_sid', session_id, samesite='Lax')
            return resp

        ai_answer, new_id = doc_qa_gpt(question, doc_text, current_response_id)
        bump(new_id)

        _start_doc_session(
            mem=mem,
            name=uploaded_file.filename,
            text=doc_text,
            summary=None,
            metadata={"ext": ext}
        )

        mem.response_id = new_id
        mem.last_doc_question = question

        resp = jsonify({'answer': ai_answer, 'response_id': current_response_id})
        resp.set_cookie('chat_sid', session_id, samesite='Lax')
        return resp


    try:
        question_cat, new_id = question_classification(question, current_response_id)
        bump(new_id)
        if (
            getattr(mem, "doc_session_active", False)
            and _looks_like_doc_followup(question, mem)

            and not _looks_like_vector_intent(question)
            and not _looks_like_graph_intent(question)
        ):
            history = _build_history(mem)
            tools_local = _make_doc_tools(mem)
            doc_list = ", ".join([d["name"] for d in getattr(mem, "docs", [])])
            history = [{"role": "system", "content":
                        f"Session has {len(getattr(mem, 'docs', []))} document(s): {doc_list}. "
                        f"Use 'doc_qa_session' to ground answers if the user refers to the uploaded doc or its summary."}] + history

            final, trace, new_id = plan_and_act(
                llm=call_llm,
                history=history,
                user_msg=question,
                memory=vars(mem),
                tools=tools_local,
                previous_response_id=getattr(mem, "response_id", None)
            )
            mem.response_id = new_id
            mem.add_turn(question, final, trace)

            resp = jsonify({'answer': final, 'response_id': current_response_id})
            resp.set_cookie('chat_sid', session_id, samesite='Lax')
            return resp
        
        elif question_cat['category'] == 'A':  # vector database
            _clear_doc_session(mem)  # or set mem.doc_session_active = False
            context = query_chromadb_langchain(question)
            ai_answer, new_id = get_gpt_answer_semantic(question, context, current_response_id)
            bump(new_id)
            resp = jsonify({'answer': ai_answer, 'response_id': current_response_id})
            resp.set_cookie('chat_sid', session_id, samesite='Lax')
            return resp

        elif question_cat['category'] == 'B':  # graph database
            _clear_doc_session(mem)
            ai_answer, new_id = get_response_from_graph(question)
            bump(new_id)
            resp = jsonify({'answer': ai_answer, 'response_id': current_response_id})
            resp.set_cookie('chat_sid', session_id, samesite='Lax')
            return resp

        
        else:
            history = _build_history(mem)
            tools_local = {}
            final, trace, new_id = plan_and_act(
                llm=call_llm,
                history=history,
                user_msg=question,
                memory=vars(mem),
                tools=tools_local,
                previous_response_id=getattr(mem, "response_id", None)
            )
            mem.response_id = new_id
            mem.add_turn(question, final, trace)

            resp = jsonify({'answer': final, 'response_id': current_response_id})
            resp.set_cookie('chat_sid', session_id, samesite='Lax')
            return resp

    except ClientDisconnected:
        print("Client disconnected, aborting processing.")
        return '', 204

######################## chat bid ##########################

@app.route('/')
def index():
    return render_template('index.html')

### save user conversation
@app.route('/save_conversation', methods=['POST'])
def save_conversation():
    html = None
    if request.is_json:
        data = request.get_json(silent=True) or {}
        html = data.get('html')
    if not html and request.mimetype == 'text/plain':
        html = request.data.decode('utf-8', errors='ignore')
    if not html:
        html = request.form.get('html')

    if not html:
        return jsonify({'error': 'No HTML payload'}), 400
    out_dir = os.path.join(os.getcwd(), 'conversations')
    os.makedirs(out_dir, exist_ok=True)
    timestamp = datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
    filename = os.path.join(out_dir, f'chat_{timestamp}.html')
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(html)

    return jsonify({'status': 'saved', 'path': filename, 'bytes': len(html)}), 200


if __name__ == '__main__':
    app.run(debug=True, port=5001)  ## run for local
    # app.run(host="0.0.0.0", port=5001, debug=True)  ## run for server
