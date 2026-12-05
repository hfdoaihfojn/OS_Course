"""Run the prespecified K90 E5 matrix, stopping on the first invalid trial."""
import argparse
from run_e2 import ROOT,run
from e5_metrics import report

ORDER=[
    ("wall","remote",1,"old"),("combined","remote",2,"new"),
    ("wall","remote",2,"old"),("combined","remote",2,"old"),
    ("wall","remote",2,"new"),("combined","remote",1,"old"),
    ("combined","remote",1,"old"),("wall","remote",2,"new"),
    ("combined","remote",2,"old"),("wall","remote",2,"old"),
    ("combined","remote",2,"new"),("wall","remote",1,"old")]

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("adb");p.add_argument("--wall-ready",action="store_true",required=True)
    run(p.parse_args().adb,out=ROOT/"docs/evidence/m6/e5-k90-v1",order=ORDER,summarize=report,e5=True)
