# Build SRVGGNetCompact directly as an OpenVINO graph (torch.jit.trace broken in this torch build)
import torch,numpy as np,sys,openvino as ov
from openvino import opset13 as op
name,out,H,W=sys.argv[1],int(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4]); mode=sys.argv[5] if len(sys.argv)>5 else 'avg'
sd=torch.load(f'models/{name}.pth',map_location='cpu'); sd=sd.get('params',sd)
n=max(int(k.split('.')[1]) for k in sd)
c=lambda k:sd[k].numpy().astype(np.float32)
x=op.parameter([1,3,H,W],np.float32,'input'); o=x
for i in range(0,n+1,2):
    w=c(f'body.{i}.weight'); b=c(f'body.{i}.bias')
    o=op.convolution(o,w,[1,1],[1,1],[1,1],[1,1]); o=op.add(o,b.reshape(1,-1,1,1))
    if i<n: o=op.prelu(o,c(f'body.{i+1}.weight').reshape(1,-1,1,1))
up=4
# pixel shuffle (depth_to_space, DCR vs CRD): torch uses CRD -> channels [C, r, r]
B,C=1,3
o=op.reshape(o,np.array([1,3,up,up,H,W],np.int64),False)
o=op.transpose(o,np.array([0,1,4,2,5,3],np.int64))
o=op.reshape(o,np.array([1,3,H*up,W*up],np.int64),False)
base=op.interpolate(x,np.array([H*up,W*up],np.int64),np.array([up,up],np.float32),'nearest',axes=np.array([2,3],np.int64)) if False else None
# nearest x4 of input via reshape/broadcast
t=op.reshape(x,np.array([1,3,H,1,W,1],np.int64),False)
t=op.broadcast(t,np.array([1,3,H,up,W,up],np.int64))
t=op.reshape(t,np.array([1,3,H*up,W*up],np.int64),False)
o=op.add(o,t)
if out!=up:
    assert out==2
    o=op.avg_pool(o,[2,2],[0,0],[0,0],[2,2],True,'floor')
m=ov.Model([o],[x],name)
ov.save_model(m,f'models/{name}-x{out}-{H}x{W}.xml',compress_to_fp16=True); print('ok',n)
