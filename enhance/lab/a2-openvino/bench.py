import sys,time,subprocess,numpy as np,openvino as ov
xml,dev,prec,nreq,nframes=sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4]),int(sys.argv[5])
H,W=1280,592
core=ov.Core()
cfg={'PERFORMANCE_HINT':'THROUGHPUT'}
if dev!='NPU': cfg['INFERENCE_PRECISION_HINT']=prec
cm=core.compile_model(xml,dev,cfg)
frames=np.frombuffer(subprocess.run(['ffmpeg','-v','error','-i','/home/fer/Downloads/TEST.mp4','-vf','select=gte(n\\,300)','-frames:v',str(nframes),'-f','rawvideo','-pix_fmt','rgb24','-'],capture_output=True).stdout,np.uint8).reshape(-1,H,W,3)
def prep(f): return (f.transpose(2,0,1)[None].astype(np.float32)/255)
q=ov.AsyncInferQueue(cm,nreq); res=[]
q.set_callback(lambda r,i:None)
for f in frames[:4]: q.start_async({0:prep(f)}); 
q.wait_all()
t=time.time()
for f in frames: q.start_async({0:prep(f)})
q.wait_all(); d=time.time()-t
print(f'{xml.split("/")[-1]} {dev} {prec} req={nreq} {len(frames)/d:.2f} fps  est {1684/(len(frames)/d):.0f}s')
