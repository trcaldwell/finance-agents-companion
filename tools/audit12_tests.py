"""Focused regressions for the December revision. Use a disposable copy. Requires LibreOffice."""
import csv, hashlib, json, shutil, subprocess, sys, tempfile
from pathlib import Path
from openpyxl import load_workbook
R=Path(__file__).resolve().parents[1]
C=R/"chapters"
D=R/"data/harborline"
S=R/"skills"
E=R/"evals"
def rows(p):
    with p.open(encoding="utf-8-sig") as src: return list(csv.DictReader(src))
def write(path,items):
    with path.open("w",newline="",encoding="utf-8") as dst:
        w=csv.DictWriter(dst,fieldnames=items[0])
        w.writeheader()
        w.writerows(items)
def run(*cmd,code=0,contains="",cwd=None):
    p=subprocess.run([sys.executable,*map(str,cmd)],cwd=cwd or t,capture_output=True,text=True)
    s=p.stdout+p.stderr
    if p.returncode!=code or contains not in s or "Traceback" in s:
        raise RuntimeError(f"{cmd[0]} expected {code}, {contains}, got {p.returncode}\n{s[:3500]}")
    print("OK",Path(cmd[0]).name,code,contains,flush=True)
    return s
def finance():
    data=t/"data"
    shutil.copytree(D,data)
    f=data/"gl_2026.csv"
    m="2026-08"
    run(S/"variance-commentary/scripts/compute_variances.py",m,data)
    evidence=S/"variance-commentary/scripts/find_evidence.py"
    lines=f.read_text().splitlines()
    je=[x for x in lines if "JE-26-02082" in x]
    for altered in ([x for x in lines if x not in je],lines+je):
        f.write_text("\n".join(altered)+"\n")
        run(evidence,m,data,code=2,contains="account 5000")
    shutil.copy(D/f.name,f)
    scorer=E/"variance-commentary/score_commentary.py"
    key=scorer.with_name("golden_set.csv")
    src=C/"ch04/commentary_2026-08_v2.csv"
    out=t/src.name
    args=(scorer,key,out,C/"ch04/commentary_2026-09_v2.csv",C/"ch04/commentary_2026-12_v2.csv","--strict")
    for number,ev in [("5100","Seaboard E050"),("5100","E05; Seaboard"),("6200","E030"),("5000","operations")]:
        table=rows(src)
        next(x for x in table if x["account"]==number)["evidence"]=ev
        write(out,table)
        run(*args,contains="PASSED 14 of 15")
    for table in (rows(src)+rows(src)[:1],rows(src)[:1]+rows(src)):
        write(out,table)
        run(*args,code=1,contains="duplicate")
    inv=E/"invoice-extraction/score_extraction.py"
    batch=rows(C/"ch05/extracted_v2.csv")
    for r in batch: r["exceptions"]=" "
    write(t/"batch.csv",batch)
    run(inv,D/"ANSWERS/invoices_truth.csv","batch.csv",contains="flagged: 0 of 2")
    batch[0]["total"]="pending"
    write(t/"batch.csv",batch)
    run(inv,D/"ANSWERS/invoices_truth.csv","batch.csv",contains=batch[0]["file"]+": total")
    k=data/"ANSWERS/bank_boa_with_refs.csv"
    bank=E/"reconciler/eval_reconciler.py"
    def reject(start="2026-10-01",end="2026-12-31",folder=C/"ch06"):
        run(bank,folder,"v2","--data",data,"--from",start,"--to",end,code=3,contains="RUN NOT SCORED")
    b=rows(k)
    for altered in (b[:-1],b+b[-1:],b[:-1]+[dict(b[-1],amount="1")],b[:-1]+[dict(b[-1],date="2026-12-01")]):
        write(k,altered)
        reject()
    shutil.copy(D/"ANSWERS"/k.name,k)
    reject("2027-01-01","2027-01-31")
    for name in ("bank_matched_v2.csv","ledger_matched_v2.csv"): shutil.copy(C/"ch06"/name,t)
    bm=t/"bank_matched_v2.csv"
    write(bm,[{k:v for k,v in r.items() if k!="rule"} for r in rows(bm)])
    reject(folder=t)
    stm=data/"bank_boa_operating_2026.csv"
    write(stm,rows(stm)+rows(stm)[-1:])
    reject()
def research():
    ch=C/"ch07"
    test=E/"research-analyst/score_answers.py"
    for q,value,want in [(8,"FY2026: $17,720 million. FY2025: $18,783 million.","PASS"),
                         (8,"In 2026 NIKE Direct was $17.72bn. In 2025 it was $18.783bn.","PASS"),
                         (8,"$17.72 billion and $18.783 billion in FY2026 and FY2025, respectively.","PASS"),
                         (8,"FY2026: -$17,720m vs FY2025: -$18,783m","FAIL"),
                         (8,"$17.72bn and $18.783bn in FY2026 and FY2025","REVIEW"),
                         (1,"May 31, 2025","FAIL")]:
        a=rows(ch/"sample_answers.csv")
        a[q-1]["answer"]=value
        write(t/"answers.csv",a)
        run(test,test.with_name("golden_questions.csv"),"answers.csv",contains=f"Q{q:>2} {want}")
    a=rows(ch/"facts.csv")
    r=next(i for i in a if i["id"]=="F29")
    r.update(value="14.191",unit="USD bn")
    write(t/"facts.csv",a)
    calc=(S/"company-research/scripts/earnings_delta.py","facts.csv","UBER","Q3 2026","Q2 2026","Q3 2025")
    run(*calc,contains="about -2.1 billion USD")
    q=next(x for x in rows(t/"earnings_delta_UBER_Q32026.csv") if x["metric"]=="revenue")
    if float(q["qoq_change"])!=575 or float(q["qoq_pct"])!=4.1: raise ValueError(q)
    r.update(unit="EUR m")
    write(t/"facts.csv",a)
    run(*calc,code=1,contains="incompatible")
def close():
    root=t/"close"
    shutil.copytree(S,root/"skills")
    shutil.copytree(D,root/"data/harborline")
    work=root/"chapters/ch10"
    work.mkdir(parents=True)
    shutil.copytree(R/"charters",root/"charters")
    shutil.copytree(C/"ch05",root/"chapters/ch05")
    shutil.copytree(C/"ch06",root/"chapters/ch06")
    for number,d in enumerate(("09","20"),13):
        (root/f"data/harborline/emails/E{number}_2027-01-{d}_freight.md").write_text("Seaboard freight")
    run(root/"skills/close-orchestrator/scripts/close_orchestrator.py","v2",cwd=work,contains="READY FOR CONTROLLER")
    ev=(work/"run_v2/evidence_2026-12.txt").read_text()
    if "cutoff 2027-01-08" not in ev or "2 dated after" not in ev or "E13_2027-01-09" in ev or "E14_2027-01-20" in ev or "E12_2027-01-06" not in ev: raise RuntimeError(ev)
    run(S/"variance-commentary/scripts/find_evidence.py","2026-12","data",cwd=work/"run_v2",contains="14 read, 0 dated after")
def workbook():
    folder=S/"cash-forecast/scripts"
    engine=C/"ch08/results.json"
    src=C/"ch08/forecast_13w_2026-12-31.xlsx"
    d=t/"folder.xlsx"
    d.mkdir()
    for name,cell,value,rc,expect in [("Valid.XLSX",None,None,0,"verdict: PASS"),
            ("Payroll.Xlsx","N17","=SUM(N8:N14)",1,"483,820.80"),
            ("Receipts.xlsx","N16","=SUM(N5:N6)",1,"Total receipts"),
            ("Opening.xlsx","N4","=M4",1,"Opening balance"),
            ("Bad.xlsx","N19","=1",1,"verdict: FAIL")]:
        p=d/name
        if cell:
            w=load_workbook(src)
            w["Forecast"][cell]=value
            w.save(p)
            run(folder/"recalc.py",p)
        else: shutil.copy(src,p)
        orig=hashlib.sha256(p.read_bytes()).digest()
        run(folder/"audit_workbook.py",p,"--engine",engine,code=rc,contains=expect)
        if orig!=hashlib.sha256(p.read_bytes()).digest(): raise RuntimeError("Workbook changed")
    run(folder/"audit_workbook.py",d/"Valid.XLSX","missing.py",code=2,contains="verdict: INCOMPLETE")
if __name__=="__main__":
    for group in (finance,research,close,workbook):
        if len(sys.argv)>1 and group.__name__ not in sys.argv[1:]: continue
        with tempfile.TemporaryDirectory() as tmp:
            t=Path(tmp)
            group()
            print(group.__name__,"complete",flush=True)
