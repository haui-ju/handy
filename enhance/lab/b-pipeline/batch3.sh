#!/bin/bash
cd /home/fer/Docs/@fer/handy/enhance/lab/b-pipeline
while pgrep -f batch2.sh >/dev/null; do sleep 5; done
PY=../a2-openvino/.venv/bin/python; V=/home/fer/Downloads/TEST.mp4; O=../work/b/out
$PY run.py $V $O/c8b_posthigh.mp4 --tag c8b_posthigh --filter invierno --stab suave --post high > ../work/b/c8b_posthigh.log 2>&1
