import os
from dotenv import load_dotenv
from prompts import FUSION_PROMPT
import json
from azure_openai_info import azure_openai_response


load_dotenv()


def get_gpt_answer(query, current_response_id):
    messages = [
        {
            "role": "system",
            "content": FUSION_PROMPT
        },
        {
            "role": "user", "content": f"Question:\n{query}\n\nAnswer:"
        }
    ]
    
    response, id = azure_openai_response(messages, current_response_id)

    return response, id

def question_classification(question, current_response_id):
    question_cat, id = get_gpt_answer(question, current_response_id)
    question_cat_dict = json.loads(question_cat)
    print(question_cat_dict)
    return question_cat_dict, id


# if __name__ == "__main__":

#     question = "which documents related to methodology"
#     question_cat = question_classification(question)

#     print(question_cat)

