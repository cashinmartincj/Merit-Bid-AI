import difflib
from docx import Document
from docx.shared import RGBColor
import fitz  
import statistics
import io


################## add line nubmers ##################
def analyze_and_number(input_path, x_offset=5, skip_thresh=5):
    doc = fitz.open(input_path)

    fontfile_map = {}
    for page in doc:
        for font in page.get_fonts(full=True):
            xref, _, name = font[0], font[2], font[2]
            if name in fontfile_map:
                continue
            try:
                finfo = doc.extract_font(xref)
                fontfile_map[name] = finfo["file"]
            except Exception:
                fontfile_map[name] = None

    for page_num, page in enumerate(doc, start=1):
        text_dict = page.get_text("dict")
        lines = []

        for block in text_dict["blocks"]:
            for line in block.get("lines", []):
                real_spans = []
                for span in line["spans"]:
                    x, y = span["origin"]
                    txt = span["text"]
                    stripped = txt.strip()

                    if stripped.isdigit() and x < x_offset + skip_thresh:
                        continue
                    if not stripped:
                        continue

                    real_spans.append(span)

                if not real_spans:
                    continue

                span0 = real_spans[0]
                y0 = span0["origin"][1]
                font0 = span0["font"]
                size0 = span0["size"]

                lines.append((y0, font0, size0))

        lines.sort(key=lambda t: t[0])
        merge_thresh = 1.0   # 1pt tolerance 
        unique = []
        for y, font, size in lines:
            if not unique or abs(y - unique[-1][0]) > merge_thresh:
                unique.append((y, font, size))
        lines = unique


        # compute & report spacing
        ys = [y for y,_,_ in lines]
        gaps = [ys[i+1] - ys[i] for i in range(len(ys)-1) if ys[i+1] - ys[i] > 0.5]
        if gaps:
            avg = statistics.mean(gaps)
            med = statistics.median(gaps)
            print(f"Page {page_num}: avg spacing={avg:.2f}pt, median={med:.2f}pt")
        else:
            print(f"Page {page_num}: not enough lines to compute spacing")

        # draw new line numbers
        for i, (y, fontname, size) in enumerate(lines, start=1):
            fontfile = fontfile_map.get(fontname)
            try:
                page.insert_text(
                    (x_offset, y),
                    str(i),
                    fontname=fontname if fontfile else "Helvetica",
                    fontsize=size,
                    fontfile=fontfile
                )
            except Exception:
                page.insert_text(
                    (x_offset, y),
                    str(i),
                    fontname="Helvetica",
                    fontsize=size
                )
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)

    doc.save('numbered_document.pdf')
    print("numbered PDF is saved")
    return doc, buf
################## add line nubmers ##################


################## extract text ##################
def extract_numbered_lines(doc, x_offset=5, number_x_tol=10, y_tol=1.5):
    """
    Returns a list (one per page) of dicts mapping line_number → line_text.
    """
    pages = []

    for page in doc:
        # collect all text spans from this page
        spans = []
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    x, y = span["origin"]
                    txt = span["text"].strip()
                    spans.append({"x": x, "y": y, "text": txt})

        lines_map = {}
        for span in spans:
            y = span["y"]
            match_y = None
            for existing_y in lines_map:
                if abs(y - existing_y) < y_tol:
                    match_y = existing_y
                    break
            if match_y is None:
                lines_map[y] = [span]
            else:
                lines_map[match_y].append(span)

        # for each line, find left-margin number and main text
        page_map = {}
        for y, line_spans in sorted(lines_map.items()):
            number = None
            text_parts = []
            for span in line_spans:
                # is it the line number? (at left, is digits)
                if abs(span["x"] - x_offset) < number_x_tol and span["text"].isdigit():
                    number = int(span["text"])
                elif span["text"]:
                    text_parts.append(span["text"])
            if number is not None and text_parts:
                line_text = " ".join(text_parts).strip()
                page_map[number] = line_text

        pages.append(page_map)

    return pages
################## extract text ##################


################### add colored difference paragraph ####################
def add_colored_diff_paragraph(doc, diff):
    for line in diff.splitlines():
        p = doc.add_paragraph()
        if line.startswith("- "):  # deletion
            run = p.add_run(line)
            run.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)  # red
        elif line.startswith("+ "):  # addition
            run = p.add_run(line)
            run.font.color.rgb = RGBColor(0x00, 0x80, 0x00)  # green
        elif line.startswith("? "): 
            run = p.add_run(line)
            run.font.color.rgb = RGBColor(0x00, 0x00, 0xFF)  # blue or gray
        else:  # nnchanged
            p.add_run(line)
################### add colored difference paragraph ####################


################### save results to Word ####################
def save_diffs_to_word(dd, filename="revision_report.docx"):
    doc = Document()
    doc.add_heading("List of Changes", 0)
    for page, changes in dd.items():
        doc.add_heading(f"Page {page}", level=1)
        for line_no, diff in changes.items():
            doc.add_paragraph(f"Line {line_no}:", style="Intense Quote")
            add_colored_diff_paragraph(doc, diff)
    doc.save(filename)
    print(f"Report saved to '{filename}'.")
################### save results to Word ####################


######## remove minor differences on extra space ##########
def normalize(s):
    return ' '.join(s.split()) 
######## remove minor differences on extra space ##########


##################### compare two pdfs ########################
def compare_pdfs(pdf_a, pdf_b):
    pages_a = extract_numbered_lines(pdf_a)
    pages_b = extract_numbered_lines(pdf_b)
    diffs = {}  

    num_pages = max(len(pages_a), len(pages_b))
    for i in range(num_pages):
        a_map = pages_a[i] if i < len(pages_a) else {}
        b_map = pages_b[i] if i < len(pages_b) else {}
        all_lines = set(a_map) | set(b_map)
        changed = [
            n for n in sorted(all_lines)
            if normalize(a_map.get(n, '')) != normalize(b_map.get(n, ''))
        ]
        if changed:
            diffs[i+1] = changed
    return diffs
##################### compare two pdfs ########################


############## compare two pdfs with detailed changes ###############
def detailed_diffs(pdf_a, pdf_b):
    pages_a = extract_numbered_lines(pdf_a)
    pages_b = extract_numbered_lines(pdf_b)
    # report = {}

    # before your loop:
    pages_a_by_num = {i+1: pg for i, pg in enumerate(pages_a)}
    pages_b_by_num = {i+1: pg for i, pg in enumerate(pages_b)}

    report = {}
    for page, differing_lines in compare_pdfs(pdf_a, pdf_b).items():
        a_page = pages_a_by_num.get(page, {})
        b_page = pages_b_by_num.get(page, {})

        page_report = {}
        for line_no in differing_lines:
            a_text = a_page.get(line_no, "")
            b_text = b_page.get(line_no, "")
            diff   = "\n".join(difflib.ndiff([a_text], [b_text]))
            page_report[line_no] = diff

        report[page] = page_report

    return report
############## compare two pdfs with detailed changes ###############


if __name__ == "__main__":
    pdf_a = 'CF25_ITT-DFE-XX-XX-L-X-002-ITT_Clarifications-250708.pdf'
    pdf_b = 'CF25ITT-DFE-XX-XX-L-X-003-ITT-Clarifications-250710.pdf'
    doc_a = analyze_and_number(pdf_a, 'numbered_CF25_ITT-DFE-XX-XX-L-X-002-ITT_Clarifications-250708.pdf')
    doc_b = analyze_and_number(pdf_b, 'numbered_CF25ITT-DFE-XX-XX-L-X-003-ITT-Clarifications-250710.pdf')
    
    dd = detailed_diffs(doc_a, doc_b)
    save_diffs_to_word(dd)
    


