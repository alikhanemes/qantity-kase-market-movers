"""Reproduce this fixed-cutoff run, offline by default. Usage: python rerun.py"""
import argparse,os,subprocess,sys
from pathlib import Path

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-network',action='store_true',help='Allow retrieval only if an exact cached URL is missing; never refresh successful cache entries.')
    args=parser.parse_args();root=Path(__file__).resolve().parent
    env=os.environ.copy();env['KASE_OFFLINE']='0' if args.allow_network else '1';env['PYTHONIOENCODING']='utf-8'
    for script in ('finalize_notes.py','run_screen.py','history_probe_collect.py','run_screen.py','verify_sources.py','verify_calculations.py','build_artifacts.py'):
        print('Running '+script,flush=True)
        subprocess.run([sys.executable,str(root/script)],cwd=root,env=env,check=True)
    print('Reproduction complete. Open review_index.html or report.md.')

if __name__=='__main__':main()
