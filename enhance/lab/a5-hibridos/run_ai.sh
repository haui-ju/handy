#!/bin/bash
# uso: run_ai.sh indir outdir scale [extra args]  -> imprime segundos y fps
R=/home/fer/Docs/@fer/handy/enhance/vendor
in=$1; out=$2; s=$3; shift 3
mkdir -p $out; n=$(ls $in|wc -l)
a=$(date +%s%N)
$R/bin/realesrgan-ncnn-vulkan -i $in -o $out -s $s -n realesr-animevideov3 -m $R/models/realesrgan -f png "$@" >/dev/null 2>&1
b=$(date +%s%N)
python3 -c "d=($b-$a)/1e9;print(f'{d:.1f}s {$n/d:.3f} fps  ($out)')"
