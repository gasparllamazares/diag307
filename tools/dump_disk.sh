#!/usr/bin/env bash
# Vuelca la partición C: de la VM (HDD_9.91.vmdk) a una imagen NTFS dispersa.
#
# El home está cifrado con eCryptfs, que NO admite archivos dispersos: una imagen allí
# ocupa los 60 GB enteros y llena el disco. Por eso la imagen va fuera del home, en un
# sistema de ficheros ext4 (por defecto /var/tmp/can-re/), donde solo ocupa ~15 GB.
# Aborta y borra la imagen si el espacio libre baja de MIN_FREE_GB.
#
# Uso: tools/dump_disk.sh [salida]   (por defecto /var/tmp/can-re/disk_C.ntfs)
# Después: 7z l <imagen>  ·  7z x <imagen> -o<destino> '<ruta>'  ·  ntfsls/ntfscat <imagen> ...
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VMDK="$ROOT/Diagbox_9.091/HDD_9.91.vmdk"
OUT="${1:-/var/tmp/can-re/disk_C.ntfs}"
MIN_FREE_GB="${MIN_FREE_GB:-20}"

mkdir -p "$(dirname "$OUT")"
fstype=$(df --output=fstype "$(dirname "$OUT")" | tail -1)
if [ "$fstype" = "ecryptfs" ]; then
  echo "ERROR: $OUT está en eCryptfs (no admite archivos dispersos). Usa una ruta fuera del home." >&2
  exit 1
fi

( 7z x -so "$VMDK" 1.ntfs 2>/dev/null | cp --sparse=always /dev/stdin "$OUT" ) &
pid=$!
while kill -0 "$pid" 2>/dev/null; do
  avail_kb=$(df --output=avail -k "$(dirname "$OUT")" | tail -1)
  if [ "$avail_kb" -lt $((MIN_FREE_GB * 1024 * 1024)) ]; then
    pkill -P "$pid" || true; kill "$pid" || true; rm -f "$OUT"
    echo "ABORTADO: menos de ${MIN_FREE_GB} GB libres; imagen borrada." >&2
    exit 1
  fi
  sleep 5
done
wait "$pid"
echo "Imagen: $OUT ($(du -h "$OUT" | cut -f1) ocupados en disco)"
