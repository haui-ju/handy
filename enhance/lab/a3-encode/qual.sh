#!/bin/bash
# usage: qual.sh name fps  (VMAF/SSIM/PSNR vs raw)
W=/home/fer/Docs/@fer/handy/enhance/lab/work/a3
O=/home/fer/Docs/@fer/handy/enhance/lab/a3-encode
f=$O/out/$1_$2.mp4
ffmpeg -nostdin -hide_banner -y -i $f -f rawvideo -pix_fmt yuv420p10le -s 1080x2336 -r $2 -i $W/r$2.yuv -lavfi "[0:v]format=yuv420p10le[d];[d][1:v]libvmaf=feature=name=psnr|name=float_ssim:n_threads=8:n_subsample=5:log_path=$O/out/$1_$2.json:log_fmt=json" -f null - 2>&1 | grep -E "VMAF score" | sed "s/.*VMAF score: //" > $O/out/$1_$2.vmaf
python3 - <<PY >> $O/quality.tsv
import json
d=json.load(open("$O/out/$1_$2.json"))["pooled_metrics"]
print("$1\t$2\t%.2f\t%.4f\t%.2f"%(d["vmaf"]["mean"],d["float_ssim"]["mean"],d["psnr_y"]["mean"]))
PY
