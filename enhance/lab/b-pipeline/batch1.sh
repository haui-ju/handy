#!/bin/bash
cd /home/fer/Docs/@fer/handy/enhance/lab/b-pipeline
PY=../a2-openvino/.venv/bin/python; V=/home/fer/Downloads/TEST.mp4; O=../work/b/out
r(){ tag=$1; shift; $PY run.py $V $O/$tag.mp4 --tag $tag "$@" > ../work/b/$tag.log 2>&1; }
r c3_inv_suave --filter invierno --stab suave
r c1_noai_plain --noai --filter none --stab none
r c2_ai_plain --filter none --stab none
r c4_inv_normal --filter invierno --stab normal
r c5_sobrio_suave --filter sobrio --stab suave
r c6_fp16 --filter invierno --stab suave --model fp16
r c7_w07 --filter invierno --stab suave --w 0.7
r c8_posthigh --filter invierno --stab suave --post high
r c9_1080 --filter invierno --stab suave --size 1080x2336
