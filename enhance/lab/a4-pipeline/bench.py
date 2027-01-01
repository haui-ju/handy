"""Tiny timing harness: bench.py name [-t secs] -- ffmpeg args... ; appends to results.tsv"""
import subprocess, sys, time, os
name = sys.argv[1]; args = sys.argv[2:]
os.chdir("/home/fer/Docs/@fer/handy/enhance/lab/work/a4")
s = time.time()
p = subprocess.run(["ffmpeg","-hide_banner","-nostdin","-loglevel","error","-y",*args],capture_output=True,text=True)
d = time.time()-s
open(f"/home/fer/Docs/@fer/handy/enhance/lab/a4-pipeline/results.tsv","a").write(f"{name}\t{d:.1f}\t{p.returncode}\t{p.stderr.strip()[-200:]!r}\n")
print(f"{name}: {d:.1f}s rc={p.returncode} {p.stderr.strip()[-300:]}")
