# usb

Formatear una USB, ponerle contraseña y copiar una carpeta.

Instala lo necesario:

```bash
sudo pacman -S --needed cryptsetup rsync udiskie
```

## Paso a paso

> Borra toda la USB. Si olvidas la contraseña, pierdes los archivos.

**1. Mira el nombre de tu USB:**

```bash
lsblk -o NAME,SIZE,TRAN,VENDOR,MOUNTPOINTS
```

```
NAME          SIZE TRAN   VENDOR   MOUNTPOINTS
sda            15G usb    AI
└─sda1         15G                 /run/media/fer/DS1
nvme0n1     476,9G nvme
└─nvme0n1p5   200G nvme            /
```

Aquí es `sda`. Si la tuya tiene otro nombre, cámbialo en los comandos. `nvme0n1` es la laptop, no lo toques.

**2. Pausa la ventana de contraseña, para que no abra la USB a mitad:**

```bash
systemctl --user stop udiskie
```

**3. Desmonta y cierra la USB:**

```bash
udiskie-umount --force --no-detach --no-eject /dev/sda
```

**4. Borra todo y crea una partición nueva:**

```bash
sudo sfdisk --wipe always --wipe-partitions always /dev/sda <<< $'label: gpt\n,,L'
```

**5. Ponle contraseña.** Escribe `YES` en mayúsculas y luego la contraseña dos veces. Si dice `Operación abortada`, repítelo:

```bash
sudo cryptsetup luksFormat --type luks2 /dev/sda1
```

**6. Ábrela con la contraseña:**

```bash
sudo cryptsetup open /dev/sda1 miusb
```

**7. Dale formato y nombre.** Cambia `videos` por el nombre que quieras, de hasta 16 letras y sin espacios. Usa ese mismo nombre en los pasos 10 y 11:

```bash
sudo mkfs.ext4 -m 0 -L videos -E root_owner=$(id -u):$(id -g) /dev/mapper/miusb
```

**8. Ciérrala:**

```bash
sudo cryptsetup close miusb
```

**9. Activa otra vez la ventana y escribe la contraseña cuando salga:**

```bash
systemctl --user start udiskie
```

**10. Copia la carpeta y espera a `COPIA TERMINADA`:**

```bash
rsync -a --info=progress2 --no-inc-recursive /mnt/data/result/optimize /run/media/$USER/videos/ && sync && echo "COPIA TERMINADA"
```

**11. Sácala:**

```bash
udiskie-umount --detach /run/media/$USER/videos
```

---

# Extra

Todo lo de aquí es opcional.

## Comprobar la copia

Si no muestra nada, son iguales:

```bash
diff -r /mnt/data/result/optimize /run/media/$USER/videos/optimize
```

## Copiar con cp

No muestra el progreso:

```bash
cp -r --preserve=timestamps /mnt/data/result/optimize /run/media/$USER/videos/ && sync && echo "COPIA TERMINADA"
```

## Volver a pedir la contraseña

Si la ventana no salió:

```bash
udiskie-mount -a
```

## Cambiar el nombre

Con la USB abierta. No borra los archivos. Cambia `fotos` por el nombre nuevo:

```bash
sudo e2label "$(findmnt -no SOURCE /run/media/$USER/videos)" fotos
```

Sácala y vuelve a conectarla. Ahora estará en `/run/media/$USER/fotos`.

## Cambiar la contraseña

No borra los archivos:

```bash
sudo cryptsetup luksChangeKey /dev/sda1
```

## Comprimir en 7z con contraseña

Instala `7z`:

```bash
sudo pacman -S --needed 7zip
```

Guarda una carpeta en un solo archivo, con contraseña y nombres ocultos:

```bash
7z a -mx=0 -mhe=on -p /mnt/data/respaldo.7z /mnt/data/result/optimize
```

Lo mismo, con un solo archivo:

```bash
7z a -mx=0 -mhe=on -p /mnt/data/video.7z /mnt/data/result/optimize/video.mp4
```

Lo mismo, dividido en partes de 1900 MB:

```bash
7z a -mx=0 -mhe=on -p -v1900m /mnt/data/respaldo.7z /mnt/data/result/optimize
```

Comprueba que quedó bien. Debe decir `Everything is Ok`.

```bash
7z t /mnt/data/respaldo.7z
```

Extrae todo en la carpeta `recuperado`:

```bash
7z x /mnt/data/respaldo.7z -o/mnt/data/recuperado
```

`-mx=0` no comprime, ideal para fotos y videos. Para documentos usa `-mx=9`.

## Probar si la USB guarda bien

Instala el programa de prueba:

```bash
sudo pacman -S --needed f3
```

Llena el espacio libre con archivos de prueba:

```bash
f3write /run/media/$USER/videos
```

Los lee y revisa que no se dañaron. `Data LOST` debe ser 0.

```bash
f3read /run/media/$USER/videos
```

Borra los archivos de prueba:

```bash
rm /run/media/$USER/videos/*.h2w
```

## Formatear sin contraseña

Haz los pasos 1 a 4, luego este y sigue en el 9:

```bash
sudo mkfs.ext4 -m 0 -L videos -E root_owner=$(id -u):$(id -g) /dev/sda1
```

## Borrar a fondo

Entre los pasos 3 y 4. Sobrescribe todo para que no se recupere lo anterior; tarda horas:

```bash
sudo dd if=/dev/zero of=/dev/sda bs=4M oflag=direct status=progress
```

## Reparar si se desconectó de golpe

Solo para una USB con contraseña.

Evita que la USB se abra sola mientras la reparas:

```bash
systemctl --user stop udiskie
```

La abre con la contraseña, sin montarla:

```bash
sudo cryptsetup open /dev/sda1 miusb
```

Busca errores y pregunta antes de corregirlos:

```bash
sudo e2fsck -f /dev/mapper/miusb
```

La cierra:

```bash
sudo cryptsetup close miusb
```

Vuelve a activar la ventana de la contraseña:

```bash
systemctl --user start udiskie
```

Si estabas copiando, repite el `rsync` con `-ac` en lugar de `-a`: también revisa lo que ya se había copiado.

## Configurar udiskie

Se hace una sola vez. Crea estos dos archivos:

`~/.config/udiskie/config.yml`

```yaml
program_options:
  automount: true
  password_prompt: builtin:gui
  password_cache: false
```

`~/.config/systemd/user/udiskie.service`

```ini
[Service]
ExecStart=/usr/bin/udiskie
Restart=on-failure

[Install]
WantedBy=graphical-session.target
```

Lo activa ahora y cada vez que inicias sesión:

```bash
systemctl --user enable --now udiskie
```
