#!/bin/sh
# ==============================================================================
# disk-janitor — Bucle de reciclaje de grabaciones por ESPACIO en disco
# ==============================================================================
# Implementa el comportamiento "grabar hasta llenar y borrar la grabación más
# antigua" (bucle infinito), independientemente de los días de retención.
#
# Complementa la retención por días de Frigate:
#   - Frigate borra por antigüedad (record.continuous.days).
#   - Este janitor borra por ESPACIO cuando el disco supera MAX_USAGE.
#
# Variables de entorno (con valores por defecto):
#   MAX_USAGE       % de uso que dispara el reciclaje        (def. 90)
#   TARGET_USAGE    % objetivo al que bajar tras limpiar      (def. 85)
#   CHECK_INTERVAL  segundos entre chequeos                   (def. 60)
#   REC_DIR         carpeta de grabaciones                    (def. /media/frigate/recordings)
# ==============================================================================

REC_DIR="${REC_DIR:-/media/frigate/recordings}"
MAX_USAGE="${MAX_USAGE:-90}"
TARGET_USAGE="${TARGET_USAGE:-85}"
CHECK_INTERVAL="${CHECK_INTERVAL:-60}"

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] [janitor] $*"
}

get_usage() {
  # % de uso entero del sistema de archivos donde vive REC_DIR
  df -P "$REC_DIR" 2>/dev/null | awk 'NR==2 {gsub(/%/,"",$5); print $5}'
}

log "Iniciado. REC_DIR=$REC_DIR  MAX=${MAX_USAGE}%  TARGET=${TARGET_USAGE}%  INTERVAL=${CHECK_INTERVAL}s"

# Espera a que exista la carpeta (Frigate la crea al primer arranque)
while [ ! -d "$REC_DIR" ]; do
  log "Esperando a que exista $REC_DIR ..."
  sleep 10
done

while true; do
  USAGE="$(get_usage)"

  if [ -z "$USAGE" ]; then
    log "ADVERTENCIA: no se pudo leer el uso del disco ($REC_DIR). Reintentando."
    sleep "$CHECK_INTERVAL"
    continue
  fi

  if [ "$USAGE" -ge "$MAX_USAGE" ]; then
    log "Disco al ${USAGE}% (umbral ${MAX_USAGE}%). Iniciando reciclaje hasta ${TARGET_USAGE}%..."
    DELETED=0

    while :; do
      CUR="$(get_usage)"
      [ -z "$CUR" ] && break
      [ "$CUR" -lt "$TARGET_USAGE" ] && break

      # Archivo .mp4 más antiguo (por mtime). Estructura Frigate:
      #   YYYY-MM-DD/HH/<camara>/MM.SS.mp4
      # Nota: BusyBox (Alpine) NO soporta 'find -printf'; usamos 'stat -c'.
      OLDEST="$(find "$REC_DIR" -type f -name '*.mp4' -exec stat -c '%Y %n' {} + 2>/dev/null \
                | sort -n | head -1 | cut -d' ' -f2-)"

      if [ -z "$OLDEST" ]; then
        log "No quedan .mp4 que borrar pero el disco sigue al ${CUR}%. Revisa espacio ocupado por otros datos."
        break
      fi

      rm -f "$OLDEST" && DELETED=$((DELETED + 1))
    done

    # Elimina carpetas vacías que quedan tras borrar segmentos
    # (-mindepth 1 evita borrar la propia carpeta REC_DIR)
    find "$REC_DIR" -mindepth 1 -type d -empty -delete 2>/dev/null

    log "Reciclaje completado. Archivos borrados: ${DELETED}. Uso actual: $(get_usage)%."
  fi

  sleep "$CHECK_INTERVAL"
done
