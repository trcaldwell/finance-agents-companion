"""reread_documents.py - The Reviewer's own reader for sample S1 (Chapter 10). Independent of the Document Extractor:
it reopens the PDF, reads the text layer (or OCR for a scanned page) and returns the invoice number, total and PO number
it finds. A PO not found by OCR is 'not readable', never 'absent'.
Usage: python reread_documents.py <pdf> [<pdf> ...]"""
import subprocess, re, sys, glob, tempfile, shutil

def text_of(pdf):
    t = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, text=True).stdout
    if len(t.strip()) > 40: return t, "text layer"
    d = tempfile.mkdtemp()
    try:
        subprocess.run(["pdftoppm", "-r", "200", "-png", pdf, f"{d}/p"], check=True, capture_output=True)
        pages = sorted(glob.glob(f"{d}/p*.png"))
        return "\n".join(subprocess.run(["tesseract", p, "-", "--psm", "6"], capture_output=True, text=True).stdout for p in pages), "OCR"
    finally:
        shutil.rmtree(d, ignore_errors=True)

def total_of(t):
    """The last line that says 'total' (not 'subtotal') and carries an amount; parentheses or a minus sign mean negative."""
    for line in t.splitlines()[::-1]:
        if re.search(r"\btotal\b", line, re.I) and not re.search(r"sub\s*total", line, re.I):
            m = re.findall(r"-?\(?\$?\s?-?[\d,]+\.\d{2}\)?", line)
            if m:
                v = m[-1]
                return (-1 if ("-" in v or "(" in v) else 1) * float(re.sub(r"[^\d.]", "", v))
    return None

def reread(pdf):
    t, how = text_of(pdf)
    m = re.search(r"(?:Invoice|Credit memo|Memo)\s*(?:no\.?|number|#)\s*:?\s*([A-Z0-9][\w-]+)", t, re.I)
    po = re.search(r"PO\s*(?:number|no\.?)\s*:?\s*(PO-\d{2}-\d{4})", t, re.I)
    return dict(method=how, invoice_no=m.group(1) if m else None, total=total_of(t), po_number=po.group(1) if po else None, pages=t.count("\f") or 1)

if __name__ == "__main__":
    for p in sys.argv[1:]: print(p, reread(p))
