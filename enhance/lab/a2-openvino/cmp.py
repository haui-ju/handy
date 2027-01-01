import openvino as ov,numpy as np,sys
from PIL import Image
c=ov.Core()
for tag,xml in [('fp16','models/realesr-animevideov3-x2-1280x592.xml'),('int8','models/anime-x2-int8.xml')]:
    cm=c.compile_model(xml,'GPU',{'INFERENCE_PRECISION_HINT':'f16'})
    for i in (1,2,3):
        a=np.array(Image.open(f'../work/a2/in/{i}.png').convert('RGB'))
        o=cm(a.transpose(2,0,1)[None].astype(np.float32)/255)[0][0]
        o=(np.clip(o,0,1).transpose(1,2,0)*255+.5).astype(np.uint8)
        Image.fromarray(o).save(f'../work/a2/ov/{tag}_{i}.png')
        r=np.array(Image.open(f'../work/a2/ncnn/{i}.png').convert('RGB')).astype(float)
        mse=((o.astype(float)-r)**2).mean(); print(tag,i,o.shape,r.shape,10*np.log10(255**2/mse))
