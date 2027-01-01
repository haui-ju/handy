import nncf,openvino as ov,numpy as np,subprocess,sys
H,W=640,296
src=sys.argv[1]; dst=sys.argv[2]
raw=subprocess.run(['ffmpeg','-v','error','-i','/home/fer/Downloads/TEST.mp4','-vf','fps=0.25,scale=296:640:flags=area','-frames:v','14','-f','rawvideo','-pix_fmt','rgb24','-'],capture_output=True).stdout
fr=np.frombuffer(raw,np.uint8).reshape(-1,H,W,3)
ds=nncf.Dataset([f.transpose(2,0,1)[None].astype(np.float32)/255 for f in fr])
m=ov.Core().read_model(src)
q=nncf.quantize(m,ds,subset_size=len(fr),preset=nncf.QuantizationPreset.MIXED,model_type=None)
ov.save_model(q,dst); print('saved')
