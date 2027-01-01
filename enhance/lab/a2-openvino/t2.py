import time,openvino as ov,numpy as np,sys
xml,dev,hint,nreq=sys.argv[1:5]; import os; SHP=[int(v) for v in os.environ.get("SHP","1280,592").split(",")]
c=ov.Core()
cfg={'PERFORMANCE_HINT':hint}
if dev!='NPU' and len(sys.argv)>5: cfg['INFERENCE_PRECISION_HINT']=sys.argv[5]
cm=c.compile_model(xml,dev,cfg)
x=np.random.rand(1,3,*SHP).astype(np.float32)
q=ov.AsyncInferQueue(cm,int(nreq))
for i in range(3): q.start_async({0:x})
q.wait_all()
n=12;t=time.time()
for i in range(n): q.start_async({0:x})
q.wait_all();d=time.time()-t
print(xml.split('/')[-1],dev,hint,nreq,sys.argv[5:],f'{n/d:.2f} fps',flush=True)
