# FUENTES (A1 shaders)

| Archivo | URL | Licencia | SHA-256 |
|---|---|---|---|
| glsl/FSRCNNX_x2_8-0-4-1.glsl | https://github.com/igv/FSRCNN-TensorFlow/releases/download/1.1/FSRCNNX_x2_8-0-4-1.glsl | MIT (igv) | e800dbc5c1c95185cc82216c597724533ff5f2880179f256eef600f03e8dc2ae |
| glsl/FSRCNNX_x2_16-0-4-1.glsl | https://github.com/igv/FSRCNN-TensorFlow/releases/download/1.1/FSRCNNX_x2_16-0-4-1.glsl | MIT (igv) | d5a24a271e5d9a3f7f7a053b150c460a44c25b3cf7f770857d57cc3a2e1c9965 |
| glsl/ravu-lite-r4.hook | https://raw.githubusercontent.com/bjin/mpv-prescalers/master/ravu-lite-r4.hook | LGPL-3.0 | 46905b8a09a41867b351431ae1cb828e371ae1b64c4abe247e3f4acdc22c9704 |
| glsl/ravu-zoom-r3.hook | https://raw.githubusercontent.com/bjin/mpv-prescalers/master/ravu-zoom-r3.hook | LGPL-3.0 | 8d398c8e8e4c454bdcb34797dd1d02d7b9a2764ba6997d47dadb50d5f692fddb |
| glsl/ravu-r3.hook | https://raw.githubusercontent.com/bjin/mpv-prescalers/master/ravu-r3.hook | LGPL-3.0 | f3a6992ecdcb5f1d8afce96791f4a980b8a02f5ad6d6f3b2bdd0b85c2bdfad46 |
| glsl/ravu-lite-r3.hook | https://raw.githubusercontent.com/bjin/mpv-prescalers/master/ravu-lite-r3.hook | LGPL-3.0 | 59e77e138444f23db718988b015b9f496b1517f79efeb75806066d7e7ba8e928 |
| glsl/ArtCNN_C4F16.glsl | https://github.com/Artoriuz/ArtCNN/releases/download/v1.6.2/ArtCNN_C4F16.glsl | MIT | 03d0b3d31cb82c898a94a46663021a3e8f02c5a21d69c5cfdf0208de4bfd453e |
| glsl/ArtCNN_C4F32.glsl | https://github.com/Artoriuz/ArtCNN/releases/download/v1.6.2/ArtCNN_C4F32.glsl | MIT | f773bce6cf5fe7e5e5d599a695edd40df5cd7a20c3d08c4d164d07591d5bead3 |
| glsl/ArtCNN_C4F16_DN.glsl | https://github.com/Artoriuz/ArtCNN/releases/download/v1.6.2/ArtCNN_C4F16_DN.glsl | MIT | 047f33cd43ca3751b00c7c81206e076ac921c1fbc06d49f23010a0b428271acf |
| glsl/ArtCNN_C4F32_DN.glsl | https://github.com/Artoriuz/ArtCNN/releases/download/v1.6.2/ArtCNN_C4F32_DN.glsl | MIT | 6b51a6f7d75826c9492c3f78b5e60acffa24a71928e2d47c4a329423922a143c |
| glsl/Anime4K_Upscale_CNN_x2_M.glsl | https://raw.githubusercontent.com/bloc97/Anime4K/master/glsl/Upscale/Anime4K_Upscale_CNN_x2_M.glsl | MIT (reference only) | 716e02098a68f0d648761f2b96b4dd139e1cb09b174bb369fca3aa34328fff7e |

## Sintaxis que funciona (x2 = 1184x2560; para 1080 ancho: w=1080:h=2336)
```
ffmpeg -init_hw_device vulkan=vk:0 -filter_hw_device vk -i IN.mp4 \
 -vf "format=yuv420p,hwupload,libplacebo=w=1184:h=2560:upscaler=ewa_lanczossharp:downscaler=ewa_lanczos:custom_shader_path=/ruta/ravu-lite-r4.hook:format=yuv420p,hwdownload,format=yuv420p" ...
```
Medidas: lab/work/a1/bench1.txt, bench_grade.txt. Scripts: bench.sh, bench_grade.sh, frames.sh.
