"""Recalculate a trusted .xlsx working copy in place using LibreOffice. Keep the original separately."""
import sys, shutil, tempfile, subprocess, os
from pathlib import Path
from openpyxl import load_workbook
if __name__=="__main__":
    src=Path(sys.argv[1]).absolute()
    exe=shutil.which("soffice") or shutil.which("libreoffice")
    if not exe: sys.exit("Install LibreOffice and put soffice on PATH.")
    if src.is_symlink() or not src.is_file() or src.suffix.lower()!=".xlsx": sys.exit("Use an existing .xlsx working copy.")
    with tempfile.TemporaryDirectory(dir=src.parent) as d:
        path=Path(d)
        out=path/"copy.xlsx"
        subprocess.run([exe,"-env:UserInstallation="+(path/"profile").as_uri(),"--headless","--convert-to","xlsx","--outdir",d,str(src)],check=True,timeout=int(sys.argv[2]) if len(sys.argv)>2 else 90)
        result=path/(src.stem+".xlsx")
        if not result.exists(): sys.exit("Recalculation unavailable. No output file.")
        load_workbook(result,read_only=True).close()
        os.replace(result,src)
