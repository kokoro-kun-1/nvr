#!/bin/sh
# ==============================================================================
# storage-calc.sh — Calculadora de días de grabación
# Uso:  ./storage-calc.sh <num_camaras> <bitrate_mbps_por_cam> <disco_GB>
# Ej.:  ./storage-calc.sh 9 2 4000     # 9 cámaras, 2 Mbps, disco 4 TB
# ==============================================================================

CAMS="${1:-9}"
BITRATE_MBPS="${2:-2}"
DISK_GB="${3:-4000}"

# GB/día por cámara = Mbps * 0.125 (MB/s) * 86400 s / 1000 (GB)
# = Mbps * 10.8 GB/día aprox
GB_DIA_CAM=$(awk "BEGIN { printf \"%.1f\", $BITRATE_MBPS * 0.125 * 86400 / 1000 }")
GB_DIA_TOTAL=$(awk "BEGIN { printf \"%.1f\", $GB_DIA_CAM * $CAMS }")
DIAS=$(awk "BEGIN { printf \"%.1f\", $DISK_GB / ($GB_DIA_CAM * $CAMS) }")
HORAS=$(awk "BEGIN { printf \"%.1f\", $DIAS * 24 }")

echo "──────────────────────────────────────────────"
echo " Cámaras:            $CAMS"
echo " Bitrate por cámara: $BITRATE_MBPS Mbps"
echo " Disco:              $DISK_GB GB"
echo "──────────────────────────────────────────────"
echo " GB/día por cámara:  $GB_DIA_CAM GB"
echo " GB/día total:       $GB_DIA_TOTAL GB"
echo " Autonomía:          $DIAS días  (~$HORAS horas)"
echo "──────────────────────────────────────────────"
echo " (Tras esto, disk-janitor recicla lo más antiguo = bucle infinito)"
