import pdfplumber
import pandas as pd

def extract_full_table_across_pages(
    pdf_path: str,
    *,
    vert_strategy='lines',
    horz_strategy='lines',
    intersection_tolerance=5,
    snap_tolerance=3, 
    join_tolerance=20, 
) -> pd.DataFrame:
    settings = {
        "vertical_strategy":   vert_strategy,
        "horizontal_strategy": horz_strategy,
        "intersection_tolerance": intersection_tolerance,
        "snap_tolerance": snap_tolerance,
        "join_tolerance": join_tolerance,
    }

    header = None
    combined_rows = []

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            settings["explicit_vertical_lines"] = page.vertical_edges
            #settings["explicit_horizontal_lines"] = page.lines  
            raw_tables = page.extract_tables(settings)
            for raw in raw_tables:
                rows = [
                    [(cell or "").replace("\n", " ").strip() for cell in row]
                    for row in raw
                ]
                if not rows:
                    continue

                if header is None:
                    header = rows[0]
                    combined_rows.extend(rows)
                else:
                    if rows[0] == header:
                        combined_rows.extend(rows[1:])
                    else:
                        combined_rows.extend(rows)

    if not combined_rows:
        raise RuntimeError("No tables found with those settings.")

    df = pd.DataFrame(combined_rows[1:], columns=combined_rows[0])
    return df


# if __name__ == "__main__":
#     pdf_path = "CF25ITT-DFE-XX-XX-L-X-003-ITT-Clarifications-250710.pdf"

#     df = extract_full_table_across_pages(
#         pdf_path,
#         vert_strategy="lines",
#         horz_strategy="lines",
#         intersection_tolerance=5,
#         snap_tolerance=3,
#         join_tolerance=20,
#     )

#     print(f"Extracted {len(df)} rows across {len(pdfplumber.open(pdf_path).pages)} pages.")
#     df.to_excel("003-full.xlsx", index=False)
#     print("Done. Excel files written.")
