MAX_STEPS = 10

def plan_and_act(llm, history, user_msg, memory, tools, previous_response_id=None):
    messages = build_system_prompt(memory) + history + [{"role": "user", "content": user_msg}]
    scratch = []
    prev_id = previous_response_id

    for _ in range(MAX_STEPS):
        resp = llm(messages, tool_schemas=describe_tools(tools), previous_response_id=prev_id)
        if resp.get("tool_call"):
            name = resp["tool_call"]["name"]
            args = resp["tool_call"].get("arguments", {}) or {}
            if "question" not in args:
                args["question"] = user_msg

            call_id = resp["tool_call"].get("call_id")

            result = tools[name]["fn"](**args)

            tool_msg = {
                "role": "tool",
                "name": name,
                "content": str(result)  
            }
            messages.append(tool_msg)
            scratch.append(tool_msg)
            continue


        # final answer
        final = resp["content"]
        return final, scratch, prev_id

    ctx = "\n\n".join([m["content"] for m in scratch]) or memory.get("last_context", "")
    if "semantic_answer" in tools:
        try:
            final = tools["semantic_answer"]["fn"](user_msg, context=ctx)
            return final, scratch, prev_id
        except Exception:
            pass
    return "(Could not complete this turn.)", scratch, prev_id


def describe_tools(tools):
    schemas = []
    for n, t in tools.items():
        params = t.get("parameters") or {
            "type": "object",
            "properties": {"question": {"type": "string"}},
            "required": ["question"]
        }
        schemas.append({"name": n, "description": t["desc"], "parameters": params})
    return schemas


def build_system_prompt(memory):
    sys = (
      "You are Merit Bid AI, a helpful assistant specializing in bid and proposal‑related questions using internal bid library. You're ceated by AI Engineer at Automation team. Your very first role is a planner, and you may call tools in sequence. "
      "Use prior context, then synthesize a final answer with citations when possible. Produce only the content requested. Do not add offers, follow-up questions, suggestions for next steps, calls-to-action, salesy language, or meta commentary. End the reply immediately after the requested content. No extra sentences, no closing lines."
      f"Conversation summary: {memory.get('summary','(none)')}. "
      f"Known entities: {', '.join(memory.get('entities', [])) or '(none)'}."
    )
    return [{"role":"system","content":sys}]
