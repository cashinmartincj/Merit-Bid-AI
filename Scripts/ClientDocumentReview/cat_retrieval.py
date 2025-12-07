import pandas as pd
from dotenv import load_dotenv
import os

load_dotenv()

base_path = os.getenv('BASE_PATH')


df = pd.read_excel(base_path + 'data_files/Classifcation Spreadsheet Template.xlsx', header=1)
df.columns = df.columns.str.strip()


def extract_responsible_people(cat_list):
    responsible_people = {}
    for category in cat_list:
        subset = df[df['ITT Documents Categories'] == category]
        if subset.empty:
            continue
        row = subset.iloc[0]
        people = [
            col for col in df.columns
            if col not in ['No', 'ITT Documents Categories']
            and str(row[col]).strip().upper() == 'Y'
        ]
        responsible_people[category] = people
    
    return responsible_people, cat_list


# if __name__ == "__main__":

#     print(extract_responsible_people('Technical Specification'))
