"""reread_documents.py - The Reviewer's own reader for sample S1 (Chapter 10). Independent of the Document Extractor:
it reopens the PDF, reads the text layer (or OCR for a scanned page) and returns the invoice number, total and PO number
it finds. A PO not found by OCR is 'not readable', never 'absent'. Each page is read on its own (text layer or OCR), so a
native page cannot hide a scanned one. complete=False means the number or the total could not be read: the verification
is incomplete and no conclusion on the amount can rest on it.
Usage: python reread_documents.py <pdf> [<pdf> ...]"""
import subprocess, re, sys, glob, tempfile, shutil

def n_pages(pdf):
    m = re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", pdf], capture_output=True, text=True).stdout)
    return int(m.group(1)) if m else 1

def text_of(pdf):
    """Page by page: the text layer where the page has one (more than 40 characters), OCR where it doesn't. A document
    with a native first page and a scanned second page is read as both, never as text-only."""
    texts, methods = [], []
    for i in range(1, n_pages(pdf) + 1):
        t = subprocess.run(["pdftotext", "-layout", "-f", str(i), "-l", str(i), pdf, "-"], capture_output=True, text=True).stdout
        if len(t.strip()) > 40: texts.append(t); methods.append("text layer"); continue
        d = tempfile.mkdtemp()
        try:
            subprocess.run(["pdftoppm", "-r", "200", "-png", "-f", str(i), "-l", str(i), pdf, f"{d}/p"], check=True, capture_output=True)
            texts.append("\n".join(subprocess.run(["tesseract", p, "-", "--psm", "6"], capture_output=True, text=True).stdout for p in sorted(glob.glob(f"{d}/p*.png"))))
            methods.append("OCR")
        finally:
            shutil.rmtree(d, ignore_errors=True)
    how = methods[0] if len(set(methods)) == 1 else "mixed (" + ", ".join(f"p{i} {m}" for i, m in enumerate(methods, 1)) + ")"
    return "\n\f".join(texts), how, len(methods)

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
    t, how, n = text_of(pdf)
    m = re.search(r"(?:Invoice|Credit memo|Memo)\s*(?:no\.?|number|#)\s*:?\s*([A-Z0-9][\w-]+)", t, re.I)
    po = re.search(r"PO\s*(?:number|no\.?)\s*:?\s*(PO-\d{2}-\d{4})", t, re.I)
    total = total_of(t)
    cur = "GBP" if re.search(r"£|\bGBP\b", t) else ("USD" if re.search(r"\$|\bUSD\b", t) else None)   # the document's own currency
    return dict(method=how if how in ("text layer", "OCR") else how, invoice_no=m.group(1) if m else None, total=total,
                po_number=po.group(1) if po else None, currency=cur, pages=n, complete=bool(m) and total is not None)   # complete=False: verification incomplete

if __name__ == "__main__":
    for p in sys.argv[1:]: print(p, reread(p))
