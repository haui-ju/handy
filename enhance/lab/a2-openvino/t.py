import time,openvino as ov,numpy as np,sys
t=time.time();c=ov.Core()
cm=c.compile_model(sys.argv[1],'GPU',{'INFERENCE_PRECISION_HINT':'f16','PERFORMANCE_HINT':'LATENCY'});print('compile',time.time()-t,flush=True)
x=np.random.rand(1,3,1280,592).astype(np.float32)
for i in range(4):
    t=time.time();cm(x);print('infer',time.time()-t,flush=True)
