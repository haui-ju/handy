#!/bin/bash
cd /home/fer/Docs/@fer/handy/enhance/lab/b-pipeline
while pgrep -f batch1.sh >/dev/null; do sleep 5; done
PY=../a2-openvino/.venv/bin/python; V=/home/fer/Downloads/TEST.mp4; O=../work/b/out
r(){ tag=$1; shift; $PY run.py $V $O/$tag.mp4 --tag $tag "$@" > ../work/b/$tag.log 2>&1; }
r d1_inv_bilinear --filter invierno --stab suave --interpol bilinear
r d2_inv_bilinear_rep --filter invierno --stab suave --interpol bilinear
r d3_sobrio_bilinear --filter sobrio --stab suave --interpol bilinear
