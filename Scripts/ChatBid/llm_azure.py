import json
import re
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv
from openai import AzureOpenAI, BadRequestError
import os

load_dotenv()

azure_openai_api_key = os.getenv('AZURE_OPENAI_API_KEY_GPT4')
azure_api_version = os.getenv('AZURE_API_VERSION')
azure_endpoint = os.getenv('AZURE_ENDPOINT_GPT4')
azure_model_name = os.getenv('AZURE_MODEL_NAME_GPT4')
azure_client = AzureOpenAI(
    api_version=azure_api_version,
    azure_endpoint=azure_endpoint,
    api_key=azure_openai_api_key
)

_RESP_ID_RE = re.compile(r"^resp_[A-Za-z0-9]+")

def _valid_resp_id(x: Optional[str]) -> Optional[str]:
    return x if isinstance(x, str) and _RESP_ID_RE.match(x) else None

def _mk_tools(tool_schemas: Optional[List[Dict[str, Any]]]) -> list:
    tools = []
    for t in tool_schemas or []:
        tools.append({
            "type": "function",
            "name": t["name"],
            "description": t.get("description", ""),
            "parameters": t.get("parameters", {"type": "object", "properties": {}})
        })
    return tools

def _messages_to_input(messages: List[Dict[str, Any]]):
    input_items = []
    system_chunks = []

    for m in messages:
        role = m.get("role", "user")
        content = m.get("content", "")

        if role == "system":
            system_chunks.append(content)
            continue

        if role == "tool":
            call_id = m.get("call_id")
            if call_id:
                input_items.append({
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": content if isinstance(content, str) else json.dumps(content)
                })
            else:
                tool_name = m.get("name") or "tool"
                input_items.append({
                    "role": "assistant",
                    "content": f"[{tool_name} result]\n{content}"
                })
            continue

        input_items.append({"role": role, "content": content})

    instructions = "\n".join(system_chunks) if system_chunks else None
    return instructions, input_items

def call_llm(messages: List[Dict[str, Any]],
             tool_schemas: Optional[List[Dict[str, Any]]] = None,
             temperature: float = 0.2,
             max_tokens: int = 800,
             previous_response_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Normalized return:
      - {"tool_call": {"name": str, "arguments": dict, "call_id": str}, "response_id": str}
      - {"content": str, "response_id": str}
    """
    instructions, input_items = _messages_to_input(messages)

    kwargs: Dict[str, Any] = {
        "model": azure_model_name,
        "input": input_items,
        "temperature": temperature,
        "max_output_tokens": max_tokens,
    }
    if instructions:
        kwargs["instructions"] = instructions
    if tool_schemas:
        kwargs["tools"] = _mk_tools(tool_schemas)

    # only pass a valid Responses id
    valid_prev = _valid_resp_id(previous_response_id)
    if valid_prev:
        kwargs["previous_response_id"] = valid_prev

    try:
        resp = azure_client.responses.create(**kwargs)
    except BadRequestError as e:
        # Gracefully handle stale/unknown previous_response_id
        msg = str(e)
        if "previous_response_not_found" in msg or "Previous response with id" in msg:
            kwargs.pop("previous_response_id", None)
            resp = azure_client.responses.create(**kwargs)
        else:
            raise

    # helper to safely read attrs whether SDK returns dict-like or object
    def _field(obj, name, default=None):
        return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)

    resp_id = _field(resp, "id")

    # 1) Tool/function call?
    for out in (_field(resp, "output") or []):
        if _field(out, "type") in ("function_call", "tool_call"):
            name    = _field(out, "name", "")
            call_id = _field(out, "call_id", None)
            raw_args = _field(out, "arguments", {}) or {}
            if not isinstance(raw_args, dict):
                try:
                    raw_args = json.loads(raw_args)
                except Exception:
                    raw_args = {}
            return {
                "tool_call": {"name": name, "arguments": raw_args, "call_id": call_id},
                "response_id": resp_id if _valid_resp_id(resp_id) else None
            }

    # 2) Otherwise return assistant text
    texts = []
    for out in (_field(resp, "output") or []):
        if _field(out, "type") == "message":
            for c in (_field(out, "content") or []):
                ctype = _field(c, "type")
                if ctype in ("output_text", "text"):
                    t = _field(c, "text", "")
                    if t:
                        texts.append(t)

    content = ("\n".join(texts).strip()
               or _field(resp, "output_text", "")
               or "")

    return {
        "content": content,
        "response_id": resp_id if _valid_resp_id(resp_id) else None
    }
