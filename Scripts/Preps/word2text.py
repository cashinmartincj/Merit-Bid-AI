from spire.doc.common import *
from spire.doc import *
import os
from dotenv import load_dotenv

load_dotenv()

base_path = os.getenv('BASE_PATH')

word_root_path = base_path + 'Preps/documents'
output_path = base_path + 'Preps/TextFiles'


def text_extraction(file_path, text_path):
    document = Document()
    document.LoadFromFile(file_path)
    document_text = document.GetText()
    with open(text_path, "w", encoding='utf-8') as file:
        file.write(document_text)

    document.Close()

if __name__ == '__main__':

    for year_folder in os.listdir(word_root_path):
        year_path = os.path.join(word_root_path, year_folder)
        
        if os.path.isdir(year_path):
            for word_file in os.listdir(year_path):
                if word_file.endswith(".docx"):
                    file_path = os.path.join(year_path, word_file)
                    file_name = word_file.replace('.docx', '.txt')

                    text_path = os.path.join(output_path, file_name)

                    text_extraction(file_path, text_path)

    print('Convert word to text completed.')
