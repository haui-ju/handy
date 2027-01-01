#!/usr/bin/env python
"""ffmpeg decode -> OpenVINO GPU async infer -> ffmpeg encode.
usage: pipeline.py model.xml in.mp4 out.mp4 [--pre HxW] [--enc vaapi|x264] [--limit N] [--nreq 3]"""
import sys,time,subprocess,threading,queue,argparse,numpy as np,openvino as ov
ap=argparse.ArgumentParser();ap.add_argument('model');ap.add_argument('inp');ap.add_argument('out')
ap.add_argument('--pre',default='1280x592',help='model input HxW (frames scaled to it)');ap.add_argument('--scale',type=int,default=2,help='model output scale vs input')
ap.add_argument('--enc',default='vaapi');ap.add_argument('--limit',type=int,default=0);ap.add_argument('--nreq',type=int,default=3);ap.add_argument('--dev',default='GPU')
a=ap.parse_args();H,W=map(int,a.pre.split('x'));OH,OW=H*a.scale,W*a.scale
fps=30
dec=['ffmpeg','-v','error','-i',a.inp,'-vf',f'scale={W}:{H}:flags=area','-f','rawvideo','-pix_fmt','rgb24']+(['-frames:v',str(a.limit)] if a.limit else [])+['-']
encv=['-vaapi_device','/dev/dri/renderD128','-vf','format=nv12,hwupload','-c:v','hevc_vaapi','-qp','20'] if a.enc=='vaapi' else ['-c:v','libx264','-preset','ultrafast','-crf','18','-pix_fmt','yuv420p']
enc=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{OW}x{OH}','-r',str(fps),'-i','-','-i',a.inp,'-map','0:v','-map','1:a?','-c:a','copy']+encv+[a.out]
cm=ov.Core().compile_model(a.model,a.dev,{'PERFORMANCE_HINT':'LATENCY','INFERENCE_PRECISION_HINT':'f16'} if a.dev=='GPU' else {})
dp=subprocess.Popen(dec,stdout=subprocess.PIPE,bufsize=W*H*3*4);ep=subprocess.Popen(enc,stdin=subprocess.PIPE,bufsize=OW*OH*3*4)
N=a.nreq;reqs=[cm.create_infer_request() for _ in range(N)];outq=queue.Queue(N*2)
def writer():
    while True:
        o=outq.get()
        if o is None:break
        ep.stdin.write(np.ascontiguousarray((np.clip(o[0].transpose(1,2,0),0,1)*255+.5).astype(np.uint8)).tobytes())
    ep.stdin.close()
wt=threading.Thread(target=writer);wt.start()
t0=time.time();n=0;pend=[]
def drain(k):
    while len(pend)>k:
        r=pend.pop(0);r.wait();outq.put(r.get_output_tensor(0).data.copy())
fsz=W*H*3
while True:
    b=dp.stdout.read(fsz)
    if len(b)<fsz:break
    x=np.frombuffer(b,np.uint8).reshape(H,W,3).transpose(2,0,1)[None].astype(np.float32)/255
    r=reqs[n%N]
    if r in pend:drain(0) if False else None
    while len(pend)>=N:drain(N-1)
    r.start_async({0:x});pend.append(r);n+=1
    if n%100==0:print(n,f'{n/(time.time()-t0):.2f} fps',flush=True)
drain(0);outq.put(None);wt.join();ep.wait()
print(f'DONE {n} frames {time.time()-t0:.1f}s {n/(time.time()-t0):.2f} fps -> {a.out}')
