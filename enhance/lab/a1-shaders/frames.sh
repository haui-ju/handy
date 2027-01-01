#!/bin/bash
# frames.sh NOMBRE W H shader|- [upscaler]  -> lab/work/a1/f/NOMBRE_{10,28,45}.png
S=/home/fer/Docs/@fer/handy/enhance/lab/a1-shaders/glsl
O=/home/fer/Docs/@fer/handy/enhance/lab/work/a1/f
name=$1; W=$2; H=$3; sh=$4; up=${5:-ewa_lanczossharp}
opt="w=$W:h=$H:upscaler=$up:downscaler=ewa_lanczos"; [ "$sh" != "-" ] && opt="$opt:custom_shader_path=$S/$sh"
for t in 10 28 45; do ffmpeg -v error -y -init_hw_device vulkan=vk:0 -filter_hw_device vk -i $O/src_$t.png -vf "format=yuv420p,hwupload,libplacebo=$opt:format=yuv420p,hwdownload,format=yuv420p" -frames:v 1 $O/${name}_$t.png; done
