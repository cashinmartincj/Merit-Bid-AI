import os
from dotenv import load_dotenv
from openai import AzureOpenAI
from langchain_openai import AzureOpenAIEmbeddings


load_dotenv()

#################### Azure OpenAI Info #####################
azure_api_version = os.getenv('AZURE_API_VERSION')

azure_openai_api_key_gpt4 = os.getenv('AZURE_OPENAI_API_KEY_GPT4')
azure_endpoint_gpt4 = os.getenv('AZURE_ENDPOINT_GPT4')
azure_model_name_gpt4 = os.getenv('AZURE_MODEL_NAME_GPT4')
azure_client_gpt4 = AzureOpenAI(
    api_version=azure_api_version,
    azure_endpoint=azure_endpoint_gpt4,
    api_key=azure_openai_api_key_gpt4
)

azure_openai_api_key_gpt5 = os.getenv('AZURE_OPENAI_API_KEY_GPT5')
azure_endpoint_gpt5 = os.getenv('AZURE_ENDPOINT_GPT5')
azure_model_name_gpt5 = os.getenv('AZURE_MODEL_NAME_GPT5')
azure_client_gpt5 = AzureOpenAI(
    api_version=azure_api_version,
    azure_endpoint=azure_endpoint_gpt5,
    api_key=azure_openai_api_key_gpt5
)
#################### Azure OpenAI Info #####################

#################### Azure embedding model #####################
azure_embedding_model_name = os.getenv('AZURE_EMBEDDING_MODEL_NAME')
azure_embedding_endpoint = os.getenv('AZURE_EMBEDDING_ENDPOINT')
azure_embedding_key = os.getenv('AZURE_EMBEDDING_KEY')
azure_embedding_model = AzureOpenAIEmbeddings(
    model=azure_embedding_model_name,
    azure_endpoint=azure_embedding_endpoint,
    api_key=azure_embedding_key,
    api_version=azure_api_version
)
#################### Azure embedding model #####################

def azure_openai_response_gpt4(messages, current_response_id=None):
    input_items = [{"role": m["role"], "content": m["content"]} for m in messages]
    response = azure_client_gpt4.responses.create(
        input=input_items,
        model=azure_model_name_gpt4,
        previous_response_id=current_response_id
    )
    current_response_id = response.id
    return response.output_text, current_response_id


def azure_openai_response(messages, current_response_id=None):
    input_items = [{"role": m["role"], "content": m["content"]} for m in messages]
    response = azure_client_gpt5.responses.create(
        input=input_items,
        model=azure_model_name_gpt5,
        previous_response_id=current_response_id
    )
    current_response_id = response.id
    return response.output_text, current_response_id