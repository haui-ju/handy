#!/bin/bash
# uso: bench.sh NOMBRE W H "shader|-" [upscaler]  -> imprime fps estacionario (60 frames, descontando arranque)
S=/home/fer/Docs/@fer/handy/enhance/lab/a1-shaders/glsl
name=$1; W=$2; H=$3; sh=$4; up=${5:-ewa_lanczossharp}
opt="w=$W:h=$H:upscaler=$up:downscaler=ewa_lanczos"
[ "$sh" != "-" ] && opt="$opt:custom_shader_path=$S/$sh"
run(){ local s=$(date +%s.%N); ffmpeg -v error -y -init_hw_device vulkan=vk:0 -filter_hw_device vk -ss 10 -i /home/fer/Downloads/TEST.mp4 -frames:v $1 -vf "format=yuv420p,hwupload,libplacebo=$opt:format=yuv420p,hwdownload,format=yuv420p" -f null - 2>&1 | head -3; echo $(date +%s.%N) $s | awk '{print $1-$2}'; }
a=$(run 6 | tail -1); b=$(run 66 | tail -1)
echo "$name ${W}x$H t6=$a t66=$b fps=$(echo $a $b | awk '{printf "%.2f",60/($2-$1)}')"
