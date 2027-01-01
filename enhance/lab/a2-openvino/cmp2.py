import openvino as ov,numpy as np
from PIL import Image
c=ov.Core();W='../work/a2/'
cms={'half_fp16':('models/realesr-animevideov3-x4-640x296.xml',1),'half_int8':('models/anime-x4-640x296-int8.xml',1)}
for tag,(x,_) in cms.items():
    cm=c.compile_model(x,'GPU',{'INFERENCE_PRECISION_HINT':'f16'})
    for i in (1,2,3):
        im=Image.open(W+f'in/{i}.png').convert('RGB').resize((296,640),Image.BOX)
        o=cm(np.array(im).transpose(2,0,1)[None].astype(np.float32)/255)[0][0]
        o=(np.clip(o,0,1).transpose(1,2,0)*255+.5).astype(np.uint8);Image.fromarray(o).save(W+f'ov/{tag}_{i}.png')
        r=np.array(Image.open(W+f'ncnn/{i}.png')).astype(float)
        print(tag,i,10*np.log10(255**2/((o-r)**2).mean()))
for i in (1,2,3):
    r=np.array(Image.open(W+f'ncnn/{i}.png')).astype(float)
    b=np.array(Image.open(W+f'in/{i}.png').convert('RGB').resize((1184,2560),Image.BICUBIC)).astype(float)
    print('bicubic',i,10*np.log10(255**2/((b-r)**2).mean()))
# crops: face-ish region (top-center) and background, 400x400 at output res
for i in (1,3):
  for nm,(y,xx) in {'top':(500,400),'mid':(1300,500)}.items():
    tiles=[]
    for t,p in [('bicubic',None),('ncnn',W+f'ncnn/{i}.png'),('fp16full',W+f'ov/fp16_{i}.png'),('half_fp16',W+f'ov/half_fp16_{i}.png'),('half_int8',W+f'ov/half_int8_{i}.png')]:
        im=Image.open(p).convert('RGB') if p else Image.open(W+f'in/{i}.png').convert('RGB').resize((1184,2560),Image.BICUBIC)
        tiles.append(np.array(im)[y:y+400,xx:xx+400])
    Image.fromarray(np.concatenate(tiles,1)).save(W+f'cmp/f{i}_{nm}.png')
