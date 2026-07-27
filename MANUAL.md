# 📖 MANUAL DE USO — ONVIFRec (NVR/CCTV con Frigate en Docker)

Manual completo del sistema de videovigilancia para 9 cámaras ONVIF/XMEye con grabación en bucle sobre disco externo. Escrito para uso diario, sin conocimientos técnicos avanzados.

---

## Índice

1. [¿Qué es y qué hace?](#1-qué-es-y-qué-hace)
2. [Requisitos](#2-requisitos)
3. [Instalación en el PC (Windows/Linux)](#3-instalación-en-el-pc)
4. [Instalación en Synology NAS](#4-instalación-en-synology-nas)
5. [Encender y apagar el sistema](#5-encender-y-apagar-el-sistema)
6. [El dashboard: ver tus cámaras](#6-el-dashboard-ver-tus-cámaras)
7. [Configurar tus cámaras XMEye](#7-configurar-tus-cámaras-xmeye)
8. [Buscar cámaras automáticamente](#8-buscar-cámaras-automáticamente)
9. [Ver y exportar grabaciones](#9-ver-y-exportar-grabaciones)
10. [La grabación en bucle (disco lleno)](#10-la-grabación-en-bucle)
11. [Grabación 24/7 vs solo movimiento](#11-grabación-247-vs-solo-movimiento)
12. [Detección de ruidos fuertes (audio)](#12-detección-de-ruidos-fuertes)
13. [Mantenimiento y solución de problemas](#13-mantenimiento-y-solución-de-problemas)
14. [Referencia rápida de comandos](#14-referencia-rápida-de-comandos)

---

## 1. ¿Qué es y qué hace?

**ONVIFRec** es tu sistema de videovigilancia (NVR) que:

- 📹 Graba **9 cámaras** ONVIF/XMEye a la vez, 24 horas al día.
- 💾 Guarda las grabaciones en un **disco externo USB o eSATA**.
- ♻️ Cuando el disco se llena, **borra automáticamente lo más antiguo** y sigue grabando (bucle infinito — nunca se detiene por falta de espacio).
- 🏃 Detecta **movimiento** y **personas/coches/animales** con IA local (sin nube).
- 🔊 Detecta **ruidos fuertes**: gritos, ladridos, alarmas, rotura de cristales.
- 🌐 Se ve desde el navegador de cualquier dispositivo de tu red.

Componentes (todos en Docker):

| Contenedor | Qué hace |
|---|---|
| `onvifrec-frigate` | El NVR: graba, detecta, muestra el dashboard |
| `onvifrec-janitor` | Vigila el disco y borra lo más antiguo al llenarse |
| `onvifrec-mqtt` | Mensajería interna de eventos (para notificaciones) |

---

## 2. Requisitos

- **Docker** instalado y corriendo (Docker Desktop en Windows, Container Manager en Synology).
- **Red local** con las cámaras conectadas (cable o WiFi).
- **Disco para grabaciones**: entre 500 GB y 4 TB (o más). En Synology: USB/eSATA formateado en **ext4**. Recomendado: disco "de vigilancia" (WD Purple, Seagate SkyHawk).
- Las **IPs y contraseña** de tus cámaras XMEye.

### ¿Cuánto graba mi disco antes de reciclar?

Con 9 cámaras a 1080p (H.265, ~2 Mbps cada una) se generan ≈ **194 GB al día**:

| Disco | Días de grabación retenida |
|---|---|
| 500 GB | ~2.5 días |
| 1 TB | ~5 días |
| 2 TB | ~10 días |
| 4 TB | ~20 días |

> Puedes calcularlo con tus valores: `sh tools/storage-calc.sh 9 2 4000` (cámaras, Mbps, GB).
> Grabando **solo con movimiento** estos números se multiplican por ~4.

---

## 3. Instalación en el PC

> En tu PC ya está instalado y corriendo. Estos pasos son por si lo montas en otro equipo.

```bash
# 1. Descargar el proyecto
git clone https://github.com/kokoro-kun-1/nvr.git
cd nvr

# 2. Crear el archivo de configuración
cp .env.example .env
#    Edita .env y pon la contraseña de tus cámaras en RTSP_PASSWORD

# 3. Poner las IPs reales de tus cámaras
#    Edita config/config.yml (ver sección 7 de este manual)

# 4. Arrancar
docker compose up -d

# 5. Abrir el dashboard
#    http://localhost:5000
```

> **Nota PC de pruebas:** en este PC se usa `docker compose -f docker-compose.test.yml`
> (igual pero graba en la carpeta local `./storage` en vez de un disco externo).

---

## 4. Instalación en Synology NAS

### Paso a paso

1. **Prepara el disco externo**
   - Conecta el disco USB/eSATA al NAS.
   - DSM → **Panel de control → Dispositivos externos** → formatear en **ext4**.
   - Anota cómo se monta (normalmente `/volumeUSB1/usbshare`).

2. **Instala Container Manager**
   - **Centro de paquetes** → busca "Container Manager" → instalar.

3. **Copia el proyecto al NAS**
   - Con File Station, crea `/volume1/docker/` si no existe.
   - Sube la carpeta del proyecto a `/volume1/docker/onvifrec/`.

4. **Apunta las grabaciones al disco externo**
   - Edita `docker-compose.yml` y cambia **en los servicios `frigate` y `disk-janitor`**:
     ```yaml
     # de esto:
     - ./storage:/media/frigate
     # a esto:
     - /volumeUSB1/usbshare/cctv:/media/frigate
     ```

5. **Configura credenciales**
   - Copia `.env.example` como `.env` y pon tu contraseña y zona horaria.

6. **Arranca**
   - Por SSH: `cd /volume1/docker/onvifrec && sudo docker compose up -d`
   - O desde Container Manager → Proyecto → Crear → seleccionar la carpeta.

7. **Abre el dashboard**: `http://IP_DEL_NAS:5000`

### Nota sobre aceleración por hardware
Si tu Synology tiene CPU Intel con gráficos integrados (serie "+"), deja el bloque `devices: /dev/dri/renderD128` del compose. Si da error al arrancar, coméntalo (funcionará por CPU).

---

## 5. Encender y apagar el sistema

Todos los comandos se ejecutan **dentro de la carpeta del proyecto**.

| Acción | Comando |
|---|---|
| ▶️ Encender todo | `docker compose up -d` |
| ⏹️ Apagar todo | `docker compose down` |
| 🔄 Reiniciar (tras cambiar config) | `docker compose restart frigate` |
| 👀 Ver que todo corre | `docker ps` |
| 📜 Ver logs del NVR | `docker compose logs -f frigate` |
| 📜 Ver el reciclaje de disco | `docker compose logs -f disk-janitor` |

> En este PC de pruebas añade `-f docker-compose.test.yml` después de `docker compose`.

El sistema **arranca solo** si se reinicia el equipo (política `restart: unless-stopped`), salvo que lo hayas apagado tú con `down`.

---

## 6. El dashboard: ver tus cámaras

### URLs de acceso

| URL | Qué es | Login |
|---|---|---|
| `http://localhost:5000` | Dashboard directo | ❌ Sin contraseña |
| `https://localhost:8971` | Dashboard seguro | ✅ Usuario `admin` |

(Fuera del PC, sustituye `localhost` por la IP del equipo, ej. `http://192.168.1.200:5000`.)

> ⚠️ El puerto 8971 usa HTTPS con certificado autofirmado: el navegador avisará
> "la conexión no es privada" → pulsa **Avanzado → Continuar**. Es normal.
> 🔐 En el 8971, si no conoces la contraseña, mírala en los logs del primer arranque:
> `docker logs onvifrec-frigate 2>&1 | grep -A2 "Password"`

### Qué hay en cada sección del dashboard

- **Live (inicio)** — mosaico con el video en vivo de las 9 cámaras. Clic en una para verla grande.
- **Review** — eventos detectados (personas, movimiento, sonidos) organizados por hora, con miniaturas. Es donde revisas "¿qué pasó hoy?".
- **Explore** — búsqueda de objetos detectados (ej. "todas las personas de ayer").
- **Export** — descargar clips de video a tu PC (ver sección 9).
- **System** (⚙️) — estado del sistema: uso de CPU, disco, estado de cada cámara, logs.

---

## 7. Configurar tus cámaras XMEye

Las cámaras se definen en el archivo **`config/config.yml`**. Ya vienen 9 preparadas (cam1…cam9) — solo tienes que cambiar IPs y credenciales.

### 7.1 Averigua la IP de cada cámara

- Mira en tu router (lista de dispositivos conectados), o
- Usa el buscador incluido (sección 8), o
- Usa la app del fabricante (XMEye / VMS).

**Recomendado:** asigna IP fija a cada cámara desde el router (reserva DHCP) para que no cambien.

### 7.2 Pon la contraseña en `.env`

Edita el archivo `.env`:
```ini
RTSP_PASSWORD=LaContraseñaDeTusCamaras
```
Esa contraseña se inserta automáticamente donde aparece `{FRIGATE_RTSP_PASSWORD}` en la config.

### 7.3 Cambia las IPs en `config/config.yml`

Busca la sección `go2rtc: streams:` y cambia cada IP de ejemplo por la real:

```yaml
    cam1_main:
      - "rtsp://admin:{FRIGATE_RTSP_PASSWORD}@192.168.1.101:554/user=admin&password={FRIGATE_RTSP_PASSWORD}&channel=1&stream=0.sdp"
    cam1_sub:
      - "rtsp://admin:{FRIGATE_RTSP_PASSWORD}@192.168.1.101:554/user=admin&password={FRIGATE_RTSP_PASSWORD}&channel=1&stream=1.sdp"
```

- `192.168.1.101` → la IP real de tu cámara 1
- `admin` → tu usuario (en XMEye casi siempre es `admin`)
- `_main` (stream=0) = calidad alta → para **grabar**
- `_sub` (stream=1) = calidad baja → para **detección** (ahorra CPU)

### 7.4 Aplica los cambios

```bash
docker compose restart frigate
```

Ve al dashboard → deberías ver el video en vivo. Si una cámara sale en negro, ve a la sección 13 (solución de problemas).

### 7.5 ¿Tu cámara no responde con esa URL?

Algunos firmwares XMEye usan otro formato. Prueba en VLC (Medio → Abrir ubicación de red) estas variantes y usa la que funcione:

```
rtsp://admin:PASS@IP:554/user=admin&password=PASS&channel=1&stream=0.sdp   ← la normal
rtsp://admin:PASS@IP:554/cam/realmonitor?channel=1&subtype=0
rtsp://admin:PASS@IP:554/live/ch00_0
```

### 7.6 Añadir o quitar cámaras

- **Añadir la cámara 10**: copia el bloque de `cam9` en las DOS secciones (`go2rtc.streams` y `cameras`), renómbralo `cam10` y cambia la IP. Reinicia Frigate.
- **Quitar una cámara**: borra su bloque en ambas secciones. Reinicia Frigate.

---

## 8. Buscar cámaras automáticamente

El proyecto incluye un **descubridor** que escanea tu red y te genera la configuración lista para pegar:

```bash
# Buscar por ONVIF (multicast):
docker compose run --rm discover

# Escanear un rango de IPs (más fiable con XMEye):
docker compose run --rm discover --scan 192.168.1.0/24

# Escanear Y probar qué URL RTSP funciona (necesita user/pass):
docker compose run --rm discover --scan 192.168.1.0/24 --user admin --password TUPASS --probe

# Solo unas IPs concretas:
docker compose run --rm discover --hosts 192.168.1.101,192.168.1.102 --user admin --password TUPASS --probe
```

El resultado incluye un bloque `go2rtc:` + `cameras:` **listo para copiar** en `config/config.yml`. Después: `docker compose restart frigate`.

---

## 9. Ver y exportar grabaciones

### Ver lo grabado
1. Dashboard → **Review**: línea de tiempo con los eventos del día (personas, movimiento, sonido). Clic en cualquiera para reproducir.
2. Para ver grabación continua: clic en una cámara → icono de **History/calendario** → navega por fecha y hora.

### Exportar un clip (guardarlo en tu PC)
1. En **Review**, clic derecho (o pulsación larga en móvil) sobre el evento → **Export**.
2. O en la vista History → botón **Export** → eliges rango de fechas/horas.
3. Los clips exportados aparecen en la sección **Export** del menú, desde donde se descargan.

> ⚠️ **Importante:** exporta pronto lo que quieras conservar. Por el bucle de disco,
> las grabaciones antiguas se borran solas cuando el disco se llena.

### ¿Dónde están los archivos físicamente?
En el disco de grabaciones: `recordings/AAAA-MM-DD/HH/nombre_camara/MM.SS.mp4` (hora UTC). En Synology: `/volumeUSB1/usbshare/cctv/recordings/...`

---

## 10. La grabación en bucle

Es la pieza que garantiza que **nunca te quedes sin grabar por disco lleno**:

- Cada 60 segundos, el contenedor `onvifrec-janitor` mide el uso del disco.
- Si supera el **90%**, borra las grabaciones **más antiguas** hasta bajar al **85%**.
- Y vuelta a empezar: graba → se llena → borra lo viejo → sigue grabando. ♾️

### Ajustar los umbrales

En el archivo `.env`:
```ini
JANITOR_MAX_USAGE=90     # % al que empieza a borrar
JANITOR_TARGET_USAGE=85  # % al que deja de borrar
JANITOR_INTERVAL=60      # cada cuántos segundos revisa
```
Tras cambiar: `docker compose up -d` (recrea el janitor con los nuevos valores).

> 💡 Con discos pequeños (500 GB) usa 85/80 para más margen de seguridad.

### Ver el bucle en acción
```bash
docker compose logs -f disk-janitor
```
Verás líneas como: `Disco al 91% — iniciando reciclaje... Archivos borrados: 42. Uso actual: 85%.`

---

## 11. Grabación 24/7 vs solo movimiento

Por defecto graba **todo, 24/7**. Si prefieres ahorrar disco (~4× más días retenidos), cambia a **solo movimiento**.

Edita `config/config.yml`, sección `record:`:

**Modo 24/7 (actual):**
```yaml
record:
  enabled: True
  continuous:
    days: 3650
```

**Modo solo movimiento:**
```yaml
record:
  enabled: True
  continuous:
    days: 0        # ← desactiva el continuo
  motion:
    days: 3650     # ← graba solo cuando hay movimiento
```

Después: `docker compose restart frigate`.

> También puedes activar/desactivar la grabación por cámara desde el dashboard
> (clic en la cámara → iconos de ajustes) o automatizarlo por horarios con Home Assistant.

---

## 12. Detección de ruidos fuertes

El sistema escucha el audio de las cámaras y crea eventos cuando detecta:

| Sonido | Etiqueta |
|---|---|
| Ladridos | `bark` |
| Gritos | `scream`, `yell` |
| Alarma de incendio | `fire_alarm` |
| Rotura de cristal | `glass` |
| Voz/habla | `speech` |
| Llanto | `crying_sobbing` |

Los eventos de sonido aparecen en **Review** igual que los de movimiento.

### Ajustar la sensibilidad
En `config/config.yml`, sección `audio:`:
```yaml
audio:
  enabled: True
  min_volume: 500    # súbelo (ej. 750) si te salta con ruido ambiente
  listen:            # quita de la lista lo que no te interese
    - bark
    - scream
    ...
```
> Requisito: la cámara debe tener micrófono y el audio activado en su propia app.

---

## 13. Mantenimiento y solución de problemas

### Una cámara sale en negro / "no frames"
1. ¿Hace ping? `ping 192.168.1.101`
2. ¿La URL funciona en VLC? (sección 7.5)
3. ¿Usuario/contraseña correctos? (pruébalos en la app XMEye)
4. Mira el error concreto: `docker compose logs frigate | grep cam1`

### El dashboard no abre
```bash
docker ps                          # ¿está onvifrec-frigate "healthy"?
docker compose logs frigate        # busca errores al final
docker compose restart frigate     # reinicio suave
```

### Olvidé la contraseña del puerto 8971
```bash
docker logs onvifrec-frigate 2>&1 | grep -B2 -A2 "Password"
```
Si no aparece, usa el puerto 5000 (sin login) o pide ayuda para resetearla.

### El disco no se recicla
```bash
docker compose logs disk-janitor   # ¿qué dice?
```
- Debe mostrar chequeos periódicos. Si dice "no se pudo leer el uso del disco", revisa que el volumen del disco externo esté bien montado en el compose.

### CPU muy alta
- Asegúrate de que la **detección** usa el substream (`_sub`, ya configurado así).
- Baja `fps` de detección a 5 (ya es el valor por defecto).
- Ideal: añade un **Google Coral USB** (~30€) y la IA pasa de CPU a TPU (config en `config.yml`, bloque `detectors`).

### Actualizar el sistema
```bash
docker compose pull      # baja versiones nuevas
docker compose up -d     # recrea con lo nuevo
```

### Copia de seguridad de la configuración
Guarda estos archivos (las grabaciones no hace falta, son cíclicas):
- `config/config.yml` · `.env` · `docker-compose.yml`
(ya están versionados en tu GitHub: https://github.com/kokoro-kun-1/nvr)

### Seguridad
- 🚫 **No abras puertos del NVR a Internet** (ni 5000 ni 8971 en el router).
- ✅ Para ver las cámaras desde fuera de casa usa una **VPN** (WireGuard, Tailscale — gratis y fácil en Synology).
- 🔑 Cambia la contraseña por defecto de las cámaras XMEye.
- ⚡ Conecta NAS y disco a un **SAI/UPS** para evitar corrupción por cortes de luz.

---

## 14. Referencia rápida de comandos

```bash
# ── Diario ──────────────────────────────────────────────
docker compose up -d                     # encender
docker compose down                      # apagar
docker ps                                # estado
docker compose logs -f frigate           # logs NVR en vivo
docker compose logs -f disk-janitor      # logs del bucle de disco

# ── Configuración ───────────────────────────────────────
nano config/config.yml                   # editar cámaras
nano .env                                # contraseña / umbrales de disco
docker compose restart frigate           # aplicar cambios de config

# ── Herramientas ────────────────────────────────────────
docker compose run --rm discover --scan 192.168.1.0/24 --user admin --password X --probe
sh tools/storage-calc.sh 9 2 4000        # calcular días de grabación

# ── Actualizar ──────────────────────────────────────────
docker compose pull && docker compose up -d
```

### URLs

| Qué | URL |
|---|---|
| Dashboard (sin login) | `http://IP:5000` |
| Dashboard (con login, HTTPS) | `https://IP:8971` |
| RTSP re-emitido por el NVR | `rtsp://IP:8554/cam1_main` |
| Proyecto en GitHub | https://github.com/kokoro-kun-1/nvr |

---

*ONVIFRec — basado en [Frigate NVR](https://docs.frigate.video). Manual v1.0.*
