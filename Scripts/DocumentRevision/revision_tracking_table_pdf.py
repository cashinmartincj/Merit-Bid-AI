import pandas as pd
from docx import Document
from docx.shared import Pt, RGBColor
import argparse
import difflib
import re


def compare_excels(file1, file2, key_col: str = 'Ref. No.') -> tuple[list[str], list[str], dict]:
    """
    Compare two Excel files based on a key column.
    Returns:
      - added: list of keys present in file2 but not in file1
      - deleted: list of keys present in file1 but not in file2
      - changes: dict mapping key -> list of (column, old_value, new_value)
    """
    # df1 = pd.read_excel(file1, dtype=str).fillna('')
    # df2 = pd.read_excel(file2, dtype=str).fillna('')
    df1 = file1
    df2 = file2

    if key_col not in df1.columns or key_col not in df2.columns:
        raise KeyError(f"Key column '{key_col}' not found in one of the files.")

    keys1 = set(df1[key_col].tolist())
    keys2 = set(df2[key_col].tolist())

    added = sorted(keys2 - keys1)
    deleted = sorted(keys1 - keys2)
    common = sorted(keys1 & keys2)

    changes = {}
    for key in common:
        row1 = df1[df1[key_col] == key].iloc[0]
        row2 = df2[df2[key_col] == key].iloc[0]
        diffs = []
        for col in df1.columns:
            v1 = row1[col] or ''
            v2 = row2.get(col, '') or ''
            if str(v1) != str(v2):
                # skip differences that are only whitespace changes
                if re.sub(r"\s+", "", str(v1)) == re.sub(r"\s+", "", str(v2)):
                    continue
                diffs.append((col, str(v1), str(v2)))
        if diffs:
            changes[key] = diffs
    return added, deleted, changes


def add_diff_runs(paragraph, old_text: str, new_text: str, is_old: bool):
    """
    Add runs to paragraph highlighting substantive differences in red.
    """
    old_words = old_text.split()
    new_words = new_text.split()
    matcher = difflib.SequenceMatcher(a=old_words, b=new_words)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        old_seg = ' '.join(old_words[i1:i2])
        new_seg = ' '.join(new_words[j1:j2])
        # skip whitespace-only diffs
        if tag != 'equal' and re.sub(r"\s+", "", old_seg) == re.sub(r"\s+", "", new_seg):
            tag = 'equal'
        segment = old_seg if is_old else new_seg
        run = paragraph.add_run(segment)
        run.font.size = Pt(10)
        if tag != 'equal':
            run.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)
        paragraph.add_run(' ')


def generate_report(
    added: list[str],
    deleted: list[str],
    changes: dict
) -> None:
    """
    Generate a Word report (.docx) in the specified format with diffs in red,
    using manual numbered prefixes that restart for each section.
    """
    doc = Document()
    doc.add_heading('List of Changes', level=0)

    # Added Keys
    doc.add_heading('Added Keys', level=1)
    if added:
        for idx, key in enumerate(added, start=1):
            p = doc.add_paragraph()
            run = p.add_run(f"{idx}. {key}")
            run.font.size = Pt(10)
            run.bold = True
    else:
        p = doc.add_paragraph("None")
        p.runs[0].font.size = Pt(10)
        p.runs[0].bold = True

    # Deleted Keys
    doc.add_heading('Deleted Keys', level=1)
    if deleted:
        for idx, key in enumerate(deleted, start=1):
            p = doc.add_paragraph()
            run = p.add_run(f"{idx}. {key}")
            run.font.size = Pt(10)
            run.bold = True
    else:
        p = doc.add_paragraph("None")
        p.runs[0].font.size = Pt(10)
        p.runs[0].bold = True

    # Changed Rows
    doc.add_heading('Changed Rows', level=1)
    if not changes:
        p = doc.add_paragraph("None")
        p.runs[0].font.size = Pt(10)
        p.runs[0].bold = True
    else:
        for idx, (key, diffs) in enumerate(changes.items(), start=1):
            # Numbered reference heading
            p_key = doc.add_paragraph()
            run_key = p_key.add_run(f"{idx}. Ref. No. {key}")
            run_key.font.size = Pt(10)
            run_key.bold = True

            # Table of differences
            table = doc.add_table(rows=1, cols=3)
            hdr_cells = table.rows[0].cells
            hdr_cells[0].text = 'Column'
            hdr_cells[1].text = 'Old Value'
            hdr_cells[2].text = 'New Value'
            for cell in hdr_cells:
                for run in cell.paragraphs[0].runs:
                    run.font.size = Pt(10)

            for col, old, new in diffs:
                row_cells = table.add_row().cells
                # Column name
                row_cells[0].paragraphs[0].add_run(col).font.size = Pt(10)
                # Old value (with red diffs)
                add_diff_runs(row_cells[1].paragraphs[0], old, new, is_old=True)
                # New value (with red diffs)
                add_diff_runs(row_cells[2].paragraphs[0], old, new, is_old=False)

            # Add a blank line after each table
            doc.add_paragraph()

    # Save document
    return doc

