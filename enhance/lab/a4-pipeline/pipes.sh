#!/bin/bash
# stage-split and raw pipe overhead tests
L=/home/fer/Docs/@fer/handy/enhance/lab/a4-pipeline; W=/home/fer/Docs/@fer/handy/enhance/lab/work/a4; T=/home/fer/Downloads/TEST.mp4
cd $W
F="ffmpeg -hide_banner -loglevel error -nostdin"
V="-init_hw_device vaapi=va:/dev/dri/renderD128 -init_hw_device vulkan=vk@va -filter_hw_device vk"
ST="vidstabtransform=input=$W/trf.trf:smoothing=6:optalgo=gauss:optzoom=1:interpol=bicubic"
UP="format=yuv420p10le,hwupload,libplacebo=w=1080:h=2336:upscaler=ewa_lanczossharp:format=p010le,hwdownload,format=p010le,hwupload=derive_device=vaapi"
run2(){ n=$1; shift; s=$(date +%s.%N); eval "$@" 2>$W/$n.err; e=$(date +%s.%N); python -c "print('$n\t%.1f'%($e-$s))" | tee -a $L/results.tsv; }
for i in 1 2; do
run2 P2_stage_split "$F -i $T -i hald.png -an -filter_complex '[0:v]hqdn3d=1.2:1.2:1.6:1.6,$ST,format=gbrp16le[a];[a][1:v]haldclut=interp=tetrahedral,format=yuv420p10le[o]' -map '[o]' -f rawvideo - | $F -y $V -f rawvideo -pix_fmt yuv420p10le -s 592x1280 -r 30 -i - -vf '$UP' -c:v hevc_vaapi -profile:v main10 -b:v 12M out_split.mp4"
done
run2 P_592_p10_nopipe "$F -i $T -an -pix_fmt yuv420p10le -f null -"
run2 P_592_p10_cat "$F -i $T -an -pix_fmt yuv420p10le -f rawvideo - | cat | $F -f rawvideo -pix_fmt yuv420p10le -s 592x1280 -r 30 -i - -f null -"
run2 P_592_rgb_cat "$F -i $T -an -pix_fmt rgb24 -f rawvideo - | cat | $F -f rawvideo -pix_fmt rgb24 -s 592x1280 -r 30 -i - -f null -"
run2 P_1080_rgb30_nopipe "$F -i $T -an -vf scale=1080:2336 -pix_fmt rgb24 -f null -"
run2 P_1080_rgb30_cat "$F -i $T -an -vf scale=1080:2336 -pix_fmt rgb24 -f rawvideo - | cat | $F -f rawvideo -pix_fmt rgb24 -s 1080x2336 -r 30 -i - -f null -"
run2 P_1080_rgb60_nopipe "$F -i $T -an -vf scale=1080:2336,fps=60 -pix_fmt rgb24 -f null -"
run2 P_1080_rgb60_cat "$F -i $T -an -vf scale=1080:2336,fps=60 -pix_fmt rgb24 -f rawvideo - | cat | $F -f rawvideo -pix_fmt rgb24 -s 1080x2336 -r 60 -i - -f null -"
