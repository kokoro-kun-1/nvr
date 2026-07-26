# ONVIFRec 🎥

Sistema CCTV/NVR self-hosted para **9 cámaras ONVIF (XMEye)** basado en **Frigate**, corriendo en **Docker** y compatible con **Synology**. Graba 24/7 en un **disco externo USB/eSATA** en **bucle infinito**: cuando el disco se llena, borra automáticamente la grabación más antigua. Incluye detección de **movimiento** y de **audio (ruidos fuertes)**.

---

## ¿Qué hace y en qué se basa?

- **Motor:** [Frigate NVR](https://frigate.video) (estándar de-facto en NVR open source; graba sin re-encode = bajo consumo de CPU).
- **Bucle de disco propio (`disk-janitor`):** Frigate solo borra por *días* de retención y hace una limpieza de emergencia cuando queda <1h de espacio. Este proyecto añade un componente que implementa el **bucle real por espacio** que pediste: vigila el % de uso y recicla lo más antiguo al superar el umbral (por defecto 90%).
- **Audio:** detecta ladridos, gritos, alarmas, rotura de cristal, voz, etc. y genera eventos.
- **9 cámaras XMEye** preconfiguradas (solo cambia IPs y contraseña).

---

## Estructura del proyecto

```
onvifrec/
├── docker-compose.yml        # Orquestación (Frigate + janitor + MQTT)
├── .env.example              # Copiar a .env y ajustar
├── config/
│   └── config.yml            # Config de Frigate (9 cámaras, audio, grabación)
├── janitor/
│   └── disk-janitor.sh       # Bucle de borrado por espacio
├── mqtt/
│   └── mosquitto.conf        # Broker de eventos
├── storage/                  # ← Grabaciones (montar el DISCO EXTERNO aquí)
└── tools/
    └── storage-calc.sh       # Calculadora de días de grabación
```

---

## Instalación en Synology (DSM 7.2+)

### 1. Preparar el disco externo
1. Conecta el disco USB/eSATA al NAS.
2. En **DSM → Panel de control → Dispositivos externos**, formatéalo en **ext4** (NO NTFS/exFAT: se necesitan permisos Linux). Se montará como `/volumeUSB1/usbshare` (o similar).

### 2. Instalar Container Manager
- **Centro de paquetes → Container Manager** (instala Docker + Compose).

### 3. Subir el proyecto
- Copia la carpeta `onvifrec/` a `/volume1/docker/onvifrec/` (usa File Station).

### 4. Configurar
```bash
cp .env.example .env
nano .env               # pon RTSP_PASSWORD (la de tus cámaras) y TZ
```
- Edita `config/config.yml`: cambia las **IP** de las 9 cámaras (192.168.1.101–109) y el **usuario** (`admin` por defecto).
- En `docker-compose.yml`, cambia el volumen de grabaciones para apuntar al disco externo:
  ```yaml
  # sustituye  ./storage:/media/frigate  por:
  - /volumeUSB1/usbshare/cctv:/media/frigate
  ```
  (haz lo mismo en el servicio `disk-janitor`).

### 5. Arrancar
```bash
cd /volume1/docker/onvifrec
sudo docker compose up -d
sudo docker compose logs -f frigate      # verificar que conecta a las cámaras
```

### 6. Acceder
- UI web autenticada: `https://IP_DEL_NAS:8971`
- En el primer acceso Frigate crea el usuario `admin` y muestra la contraseña en los logs.

---

## Cómo verificar la URL RTSP de tus cámaras XMEye

Las cámaras XMEye varían de firmware. Antes de configurar las 9, prueba **una** con VLC:

```
rtsp://admin:PASSWORD@192.168.1.101:554/user=admin&password=PASSWORD&channel=1&stream=0.sdp
```

Si no conecta, prueba estas variantes (edita `config.yml` con la que funcione):
```
rtsp://admin:PASSWORD@IP:554/cam/realmonitor?channel=1&subtype=0
rtsp://admin:PASSWORD@IP:554/live/ch00_0
```
- Puerto **RTSP**: 554  ·  Puerto **ONVIF**: normalmente 8899 en XMEye.
- Descubre cámaras con **ONVIF Device Manager** (Windows) si no sabes las IPs.

---

## 🖥️ Panel de gestión de cámaras (lo más fácil)

En vez de editar YAML a mano, usa el **panel web con un botón por cámara**:

# 👉 http://IP_DEL_NAS:5001

Desde ahí puedes, con un clic:
- **➕ Agregar cámara** — elige el tipo (XMEye, Dahua, Hikvision…), pon IP/usuario/contraseña y la URL RTSP se genera sola.
- **🧪 Probar** — verifica que la cámara conecta (con ffprobe) antes de guardar.
- **✏️ Editar** — cambia cualquier cámara existente.
- **🗑️ Borrar** — elimina una cámara.
- **🔎 Buscar cámaras en la red** — escanea la LAN.
- **🔄 Aplicar cambios** — reinicia Frigate para que tome la nueva config.

El panel escribe `config/config.yml` por ti (haciendo backup en `config.yml.bak`) y **preserva** el resto de la configuración (audio, grabación, retención). No necesitas tocar YAML nunca.

> El servicio `manager` arranca junto al NVR con `docker compose up -d`.

---

## 🔎 Buscar cámaras automáticamente (discover-cams)

El proyecto incluye un descubridor que encuentra las cámaras y **genera el bloque de config listo para pegar**. Tres modos:

### A) Con Docker (recomendado, funciona igual en Synology)
```bash
# WS-Discovery (multicast) — encuentra dispositivos ONVIF
docker compose run --rm discover

# Escaneo por rango de IPs (más fiable con XMEye)
docker compose run --rm discover --scan 192.168.1.0/24

# Escaneo + prueba real de URLs RTSP (detecta el formato correcto con ffprobe)
docker compose run --rm discover --scan 192.168.1.0/24 --user admin --password TUPASS --probe

# IPs concretas
docker compose run --rm discover --hosts 192.168.1.101,192.168.1.102 --user admin --password TUPASS --probe
```

### B) Directo con Python (si lo tienes instalado)
```bash
python3 tools/discover-cams.py --scan 192.168.1.0/24 --user admin --password TUPASS --probe
```

### Qué hace
1. **WS-Discovery** (multicast 239.255.255.250) para hallar dispositivos ONVIF.
2. **Escaneo de puertos** (554/8899/80/8000) en el rango que le des.
3. **Prueba de URLs RTSP** con los formatos típicos (XMEye, Dahua, Hikvision, genéricos) usando `ffprobe` y detecta cuál responde (`--probe`).
4. **Genera el bloque `go2rtc:` + `cameras:`** listo para copiar en `config/config.yml`.

> Sugerencia: sustituye la contraseña del bloque generado por `{FRIGATE_RTSP_PASSWORD}` y ponla en `.env` para no dejarla en texto plano.

---

## Ajustar el bucle de borrado (disco 500 GB – 4 TB)

En `.env`:
```ini
JANITOR_MAX_USAGE=90     # empieza a borrar al 90% de uso
JANITOR_TARGET_USAGE=85  # baja hasta 85% y para
JANITOR_INTERVAL=60      # revisa cada 60 s
```
> Con discos pequeños (500 GB) considera `MAX=85 / TARGET=80` para dar más margen.

El comportamiento es **independiente de los días**: graba hasta llenar → recicla lo más antiguo → sigue grabando. Bucle infinito.

---

## Grabación: 24/7 vs. solo movimiento/audio

Por defecto graba **24/7 continuo**. Para ahorrar disco (≈4x menos), en `config/config.yml`:

```yaml
record:
  continuous:
    days: 0          # <- desactiva el continuo
  motion:
    days: 3650       # <- graba solo cuando hay movimiento
  alerts:
    retain: { days: 3650, mode: motion }
```
La detección de **audio** sigue generando eventos aparte con cualquiera de los dos modos.

---

## Almacenamiento estimado (9 cámaras, 24/7)

| Calidad | Bitrate/cam | GB/día (9 cám) | Disco 500 GB | Disco 4 TB |
|---|---|---|---|---|
| 1080p H.265 | ~2 Mbps | ~194 GB | ~2.5 días | ~20 días |
| 4MP H.265 | ~4 Mbps | ~389 GB | ~1.3 días | ~10 días |
| 1080p solo movimiento | ~0.5 Mbps efec. | ~48 GB | ~10 días | ~83 días |

Usa `tools/storage-calc.sh` para calcular con tus valores.

---

## Buenas prácticas (importante en 24/7)

- **Disco de vigilancia** (WD Purple / Seagate SkyHawk): la grabación continua desgasta HDDs normales en ~2-3 años.
- **SAI/UPS**: un corte de luz durante la escritura corrompe grabaciones.
- **NO exponer** los puertos a Internet. Accede por VPN (WireGuard/Tailscale). Usa solo el puerto autenticado 8971.
- **Substream para detección**: ya configurado (baja CPU con 9 cámaras).
- **Coral USB o iGPU**: muy recomendable para IA con 9 cámaras (ver `config.yml`).

---

## Comandos útiles

```bash
docker compose up -d              # arrancar
docker compose down               # parar
docker compose logs -f frigate    # logs del NVR
docker compose logs -f disk-janitor   # ver el reciclaje en acción
docker compose restart frigate    # aplicar cambios de config.yml
docker stats                      # uso de CPU/RAM
```
