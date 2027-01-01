import numpy as np
W,H=1184,2560
ld=lambda f:np.fromfile(f,np.uint8).reshape(-1,H,W).astype(np.float32)
ai=ld('ai.raw'); lz=ld('lz.raw'); n=len(ai)
def tdiff(v): return np.mean(np.abs(v[1:]-v[:-1]))
def err(v): return np.mean(np.abs(v-ai))
def flick(v):  # temporal-diff deviation from full-AI temporal diff
    return np.mean(np.abs((v[1:]-v[:-1])-(ai[1:]-ai[:-1])))
alt=lz.copy(); alt[::2]=ai[::2]
res=lz.copy(); res[::2]=ai[::2]
for k in range(1,n,2): res[k]=np.clip(lz[k]+(ai[k-1]-lz[k-1]),0,255)
# every 3rd
alt3=lz.copy(); alt3[::3]=ai[::3]
res3=lz.copy(); res3[::3]=ai[::3]
for k in range(n):
    if k%3: res3[k]=np.clip(lz[k]+(ai[k-k%3]-lz[k-k%3]),0,255)
bl=0.5*ai+0.5*lz
for name,v in [('full AI',ai),('lanczos only',lz),('blend50',bl),('AI every2 + lanczos',alt),('AI every2 + residual carry',res),('AI every3 + lanczos',alt3),('AI every3 + residual carry',res3)]:
    print(f'{name:28s} mean|dt|={tdiff(v):.3f} err_vs_AI={err(v):.3f} flicker_dev={flick(v):.3f}')
