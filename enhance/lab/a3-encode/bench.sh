#!/bin/bash
# usage: bench.sh name fps(30|60) "pre-input args" "output args"   -> appends results.tsv
W=/home/fer/Docs/@fer/handy/enhance/lab/work/a3
O=/home/fer/Docs/@fer/handy/enhance/lab/a3-encode
name=$1; fps=$2; pre=$3; args=$4
raw=$W/r$fps.yuv; n=$((fps*10))
out=$O/out/${name}_$fps.mp4
s=$(date +%s.%N)
ffmpeg -nostdin -hide_banner -loglevel error -y $pre -f rawvideo -pix_fmt yuv420p10le -s 1080x2336 -r $fps -i $raw $args -an -movflags +faststart $out 2>$O/out/${name}_$fps.err
e=$(date +%s.%N)
sz=$(stat -c %s $out 2>/dev/null || echo 0)
if [ "$sz" -lt 1000 ]; then echo -e "$name\t$fps\tFAIL\t$(head -c 250 $O/out/${name}_$fps.err|tr '\n' ' ')" >> $O/results.tsv; exit; fi
python3 -c "
t=$e-$s;sz=$sz;n=$n
print('$name\t$fps\t%.1fs\t%.1ffps\t%.2fMB\t%.1fMbps'%(t,n/t,sz/1048576,sz*8/10/1e6))" >> $O/results.tsv
