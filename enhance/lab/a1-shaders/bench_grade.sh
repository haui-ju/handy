#!/bin/bash
# bench_grade.sh FILTRO shader|-  (66 vs 6 frames, 1184x2560)
S=/home/fer/Docs/@fer/handy/enhance/lab/a1-shaders/glsl
g=$(cat /home/fer/Docs/@fer/handy/enhance/lab/work/a1/graph_$1.txt); sh=$2
if [ "$sh" = "-" ]; then tail="format=yuv420p10le"; else
tail="format=yuv420p10le,hwupload,libplacebo=w=1184:h=2560:upscaler=ewa_lanczossharp:custom_shader_path=$S/$sh:format=yuv420p10le,hwdownload,format=yuv420p10le"; fi
run(){ local s=$(date +%s.%N); ffmpeg -v error -y -init_hw_device vulkan=vk:0 -filter_hw_device vk -ss 10 -i /home/fer/Downloads/TEST.mp4 -frames:v $1 -vf "$g,$tail" -f null - 2>&1|head -3; echo $(date +%s.%N) $s | awk '{print $1-$2}'; }
a=$(run 6|tail -1); b=$(run 66|tail -1); echo "$1 $sh fps=$(echo $a $b | awk '{printf "%.2f",60/($2-$1)}') t6=$a t66=$b"
