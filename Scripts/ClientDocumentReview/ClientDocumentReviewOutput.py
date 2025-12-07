from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.styles import Alignment, Font
import copy
from dotenv import load_dotenv
import os

load_dotenv()

base_path = os.getenv('BASE_PATH')

INPUT_FILE  = base_path + "data_files/Classifcation Spreadsheet Template.xlsx"


def ReviewOutput(doc_cls_map, OUTPUT_FILE):

    wb = load_workbook(INPUT_FILE)
    ws = wb.active

    # find the header "ITT Documents Categories" somewhere in rows 1–5
    header_row = client_col = None
    for r in range(1, 6):
        for c in range(1, ws.max_column + 1):
            if ws.cell(r, c).value == "ITT Documents Categories":
                header_row, client_col = r, c
                break
        if header_row:
            break

    if not header_row:
        raise ValueError("couldn't find 'ITT Documents Categories' in rows 1–5")

    # find the header "No"
    no_col = None
    for c in range(1, ws.max_column + 1):
        if ws.cell(header_row, c).value == "No":
            no_col = c
            break

    if not no_col:
        raise ValueError("couldn't find a header cell with value 'No' in row {}".format(header_row))

    # insert one new column to the right of client_col
    insert_col = client_col + 1
    ws.insert_cols(insert_col)

    # copy the column-width from the original "Category" column into the new one
    orig_letter = get_column_letter(client_col)
    new_letter = get_column_letter(insert_col)
    ws.column_dimensions[new_letter].width = ws.column_dimensions[orig_letter].width

    # copy header‐cell style & set the new header text
    hdr_src = ws.cell(header_row, client_col)
    hdr_dst = ws.cell(header_row, insert_col)
    hdr_dst.value = "Client Document"
    if hdr_src.has_style:
        hdr_dst._style = copy.copy(hdr_src._style)

    # iterate row by row
    row = header_row + 1
    while row <= ws.max_row:
        cat = ws.cell(row, client_col).value
        docs = doc_cls_map.get(cat, []) or []
        N = len(docs)

        cat_cell = ws.cell(row, client_col)
        cat_align = Alignment(horizontal='left', vertical='center', wrapText=True, indent=0)
        cat_cell.alignment = cat_align

        no_cell = ws.cell(row, no_col)
        orig_no_value = no_cell.value
        orig_no_align = copy.copy(no_cell.alignment or Alignment())
        no_cell.alignment = Alignment(
            horizontal=orig_no_align.horizontal,
            vertical='center',
            wrapText=orig_no_align.wrapText,
            indent=orig_no_align.indent
        )

        if N <= 1:
            if N == 1:
                display_name, sharing_url = docs[0]
                dst = ws.cell(row, insert_col)
                dst.value = display_name
                if sharing_url:
                    dst.hyperlink = sharing_url
                    dst.style = "Hyperlink"
                    color = "0000FF"   # blue for real links
                else:
                    color = "000000"  # black for None

                # copy fill/borders/etc from the Category cell into this hyperlink cell
                if cat_cell.has_style:
                    dst._style = copy.copy(cat_cell._style)

                align = copy.copy(cat_cell.alignment)
                align.wrapText = True
                align.indent = 0
                dst.alignment = align
                dst.font = Font(color=color)

            row += 1
            continue

        # insert (N - 1) blank rows below `row`
        ws.insert_rows(row + 1, amount=N - 1)
        start_merge = row
        end_merge = row + N - 1

        # merge the Category column
        ws.merge_cells(
            start_row=start_merge,
            start_column=client_col,
            end_row=end_merge,
            end_column=client_col
        )
        top_cat_cell = ws.cell(start_merge, client_col)
        top_cat_cell.value = cat
        top_cat_cell.alignment = Alignment(horizontal='left', vertical='center', wrapText=True, indent=0)
        if cat_cell.has_style:
            top_cat_cell._style = copy.copy(cat_cell._style)

        # merge the "No" column
        ws.merge_cells(
            start_row=start_merge,
            start_column=no_col,
            end_row=end_merge,
            end_column=no_col
        )
        top_no_cell = ws.cell(start_merge, no_col)
        top_no_cell.value = orig_no_value
        top_no_cell.alignment = Alignment(
        horizontal=orig_no_align.horizontal,
        vertical='center',
        wrapText=orig_no_align.wrapText,
        indent=orig_no_align.indent
        )
        if no_cell.has_style:
            top_no_cell._style = copy.copy(no_cell._style)

        for i in range(N):
            display_name, sharing_url = docs[i]
            dst = ws.cell(row + i, insert_col)
            dst.value = display_name
            if sharing_url:
                dst.hyperlink = sharing_url
                dst.style = "Hyperlink"
                color = "0000FF"   # blue for real links
            else:
                color = "000000"  # black for None

            # copy fill/borders/etc from the Category cell’s style (which now lives in top_cat_cell)
            if top_cat_cell.has_style:
                dst._style = copy.copy(top_cat_cell._style)

            align = copy.copy(top_cat_cell.alignment)
            align.wrapText = True
            align.indent = 0
            dst.alignment = align
            dst.font = Font(color=color)

        row += N
    wb.save(OUTPUT_FILE)
