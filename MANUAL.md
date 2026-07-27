# 📖 MANUAL PRÁCTICO — ONVIFRec

Guía paso a paso de las 3 tareas esenciales:

1. [Agregar cámaras](#1-agregar-cámaras)
2. [Configurar el almacenamiento](#2-configurar-el-almacenamiento)
3. [Revisar las grabaciones](#3-revisar-las-grabaciones)

> Dashboard: **http://localhost:5000** (en Synology: `http://IP_DEL_NAS:5000`)

---

# 1. AGREGAR CÁMARAS

Las cámaras se definen en **un solo archivo**: `config/config.yml`. Cada cámara necesita **dos cosas**: su IP y la contraseña.

## Paso 1 — Averigua la IP de cada cámara

Opción A — **Automático** (el sistema las busca por ti):
```bash
cd D:\proyectos\onvifrec        # (en Synology: /volume1/docker/onvifrec)
docker compose run --rm discover --scan 192.168.1.0/24
```
Te mostrará las IPs que tienen pinta de cámara (puertos 554/8899 abiertos).

Opción B — **Manual**: entra a tu router y mira la lista de dispositivos conectados, o mira la IP en la app XMEye del móvil (Configuración del dispositivo → Red).

> 💡 **Consejo importante:** fija la IP de cada cámara en el router ("reserva DHCP")
> para que no cambie nunca. Si la IP cambia, la cámara "desaparece" del NVR.

## Paso 2 — Pon la contraseña de las cámaras en `.env`

Abre el archivo `.env` (está en la carpeta del proyecto) y escribe la contraseña que usan tus cámaras:

```ini
RTSP_PASSWORD=LaContraseñaDeTusCamaras
```

Con esto no hace falta repetir la contraseña en cada cámara: donde la config diga `{FRIGATE_RTSP_PASSWORD}`, se rellena sola.

## Paso 3 — Escribe la IP de cada cámara en `config/config.yml`

Abre `config/config.yml`. Verás la sección `go2rtc: → streams:` con las 9 cámaras. Cada cámara tiene **2 líneas** (video principal y video ligero):

```yaml
    cam1_main:
      - "rtsp://admin:{FRIGATE_RTSP_PASSWORD}@192.168.1.101:554/user=admin&password={FRIGATE_RTSP_PASSWORD}&channel=1&stream=0.sdp"
    cam1_sub:
      - "rtsp://admin:{FRIGATE_RTSP_PASSWORD}@192.168.1.101:554/user=admin&password={FRIGATE_RTSP_PASSWORD}&channel=1&stream=1.sdp"
```

**Lo ÚNICO que cambias es la IP** (`192.168.1.101` → la IP real de tu cámara). Hazlo en las dos líneas de cada cámara:

| Cámara | Cambia la IP en |
|---|---|
| cam1 | `cam1_main` y `cam1_sub` |
| cam2 | `cam2_main` y `cam2_sub` |
| … | … |
| cam9 | `cam9_main` y `cam9_sub` |

> Si tu usuario no es `admin`, cámbialo también (aparece 2 veces por línea).

## Paso 4 — Aplica los cambios

```bash
docker compose restart frigate
```

Espera ~20 segundos y abre el dashboard → **deberías ver el video en vivo**.

## ✔️ Comprobar que una cámara funciona

Si una cámara sale en negro:

1. **¿Responde la IP?** → `ping 192.168.1.101`
2. **¿Funciona la URL en VLC?** → VLC → Medio → Abrir ubicación de red → pega:
   ```
   rtsp://admin:TUPASS@192.168.1.101:554/user=admin&password=TUPASS&channel=1&stream=0.sdp
   ```
   - ✅ Se ve → el problema es un error de escritura en config.yml
   - ❌ No se ve → prueba estas variantes (algunos firmwares XMEye cambian):
     ```
     rtsp://admin:TUPASS@IP:554/cam/realmonitor?channel=1&subtype=0
     rtsp://admin:TUPASS@IP:554/live/ch00_0
     ```
     La que funcione en VLC es la que pones en config.yml.
3. **¿El error exacto?** → `docker compose logs frigate | grep cam1`

## ➕ Añadir una cámara nueva (la nº 10, 11…)

1. En `config/config.yml`, sección `go2rtc: → streams:`, copia las 2 líneas de `cam9` y pégalas debajo renombradas:
   ```yaml
    cam10_main:
      - "rtsp://admin:{FRIGATE_RTSP_PASSWORD}@192.168.1.110:554/user=admin&password={FRIGATE_RTSP_PASSWORD}&channel=1&stream=0.sdp"
    cam10_sub:
      - "rtsp://admin:{FRIGATE_RTSP_PASSWORD}@192.168.1.110:554/user=admin&password={FRIGATE_RTSP_PASSWORD}&channel=1&stream=1.sdp"
   ```
2. En la sección `cameras:`, copia el bloque entero de `cam9:` y pégalo como `cam10:`, cambiando dentro `cam9_main` → `cam10_main` y `cam9_sub` → `cam10_sub`.
3. `docker compose restart frigate`

## ➖ Quitar una cámara

Borra sus líneas de `go2rtc: → streams:` Y su bloque de `cameras:`, luego `docker compose restart frigate`.

---

# 2. CONFIGURAR EL ALMACENAMIENTO

## Dónde se guardan las grabaciones

El NVR graba donde apunte esta línea del `docker-compose.yml` (aparece 2 veces: en `frigate` y en `disk-janitor` — **cambia las dos**):

```yaml
    volumes:
      - ./storage:/media/frigate      # ← AQUÍ
```

| Escenario | Pon esto |
|---|---|
| Prueba en PC | `- ./storage:/media/frigate` (carpeta del proyecto) |
| PC con disco dedicado (ej. E:) | `- /e/cctv:/media/frigate` |
| **Synology con disco USB/eSATA** | `- /volumeUSB1/usbshare/cctv:/media/frigate` |

Tras cambiarlo: `docker compose up -d` (recrea los contenedores).

### Preparar el disco externo en Synology (una sola vez)

1. Conecta el disco USB/eSATA al NAS.
2. DSM → **Panel de control → Dispositivos externos** → selecciona el disco → **Formatear** → sistema de archivos **ext4** (⚠️ no NTFS ni exFAT).
3. Se montará como `/volumeUSB1/usbshare`. Ya puedes usarlo en el compose.

## El bucle: qué pasa cuando el disco se llena

**No tienes que hacer nada** — es automático:

- El vigilante (`disk-janitor`) revisa el disco **cada 60 segundos**.
- Si el uso supera el **90%**, borra las grabaciones **más antiguas** hasta bajar al **85%**.
- El ciclo se repite para siempre: graba → llena → borra lo viejo → sigue grabando ♾️

### Cambiar los umbrales (opcional)

Edita `.env`:
```ini
JANITOR_MAX_USAGE=90     # % al que empieza a borrar
JANITOR_TARGET_USAGE=85  # % al que para de borrar
JANITOR_INTERVAL=60      # segundos entre revisiones
```
Aplicar: `docker compose up -d`

> 💡 Disco de 500 GB → usa 85/80 (más margen). Disco de 4 TB → 90/85 está bien.

### Ver el bucle funcionando

```bash
docker compose logs -f disk-janitor
```
Ejemplo de lo que verás cuando actúe:
```
[janitor] Disco al 91% (umbral 90%). Iniciando reciclaje hasta 85%...
[janitor] Reciclaje completado. Archivos borrados: 38. Uso actual: 85%.
```

## ¿Cuántos días de grabación me caben?

Con 9 cámaras grabando 24/7 a 1080p (~2 Mbps cada una) ≈ **194 GB por día**:

| Tu disco | Días guardados (24/7) | Días (solo movimiento) |
|---|---|---|
| 500 GB | ~2.5 días | ~10 días |
| 1 TB | ~5 días | ~20 días |
| 2 TB | ~10 días | ~40 días |
| 4 TB | ~20 días | ~80 días |

Calcula con tus números: `sh tools/storage-calc.sh 9 2 4000` → (cámaras, Mbps por cámara, GB del disco)

### Cambiar a "grabar solo con movimiento" (multiplica ×4 los días)

En `config/config.yml`, sección `record:`, cambia:
```yaml
record:
  enabled: True
  continuous:
    days: 0          # ← era 3650; 0 = apaga el 24/7
  motion:
    days: 3650       # ← graba solo cuando detecta movimiento
```
Aplicar: `docker compose restart frigate`

## Ver cuánto espacio queda

- Dashboard → ⚙️ **System → Storage**: uso del disco y GB por cámara.
- O por terminal: `docker exec onvifrec-frigate df -h /media/frigate`

---

# 3. REVISAR LAS GRABACIONES

Todo se hace desde el dashboard: **http://localhost:5000**

## 3.1 Ver qué ha pasado (eventos) — sección **Review**

Es la pantalla principal para el día a día:

1. Clic en **Review** (menú izquierdo).
2. Verás una **lista de eventos con miniatura**: cada vez que hubo una persona, coche, movimiento o ruido fuerte.
3. **Clic en un evento** → se reproduce el video de ese momento.
4. Arriba puedes filtrar:
   - Por **cámara** (solo cam3, por ejemplo)
   - Por **fecha**
   - Por **tipo**: Alerts (personas/coches) o Detections (todo lo demás)

> 🔊 Los eventos de **ruidos fuertes** (gritos, ladridos, cristales, alarmas) aparecen
> aquí mismo, junto a los de movimiento.

## 3.2 Ver la grabación continua de una hora concreta — **History**

Para revisar "¿qué pasó ayer entre las 3 y las 4 de la madrugada?":

1. En el dashboard, haz **clic sobre la cámara** que quieras.
2. Pulsa el icono de **History** (reloj/calendario).
3. Aparece una **línea de tiempo**: arrástrala hasta la fecha y hora que quieras.
4. El video se reproduce desde ese punto. Puedes acelerar la reproducción (1x, 2x, 4x…).

Las zonas de la línea de tiempo con color indican momentos con movimiento — te ayudan a saltar directo a lo interesante.

## 3.3 Buscar algo concreto — **Explore**

¿"Todas las personas que pasaron ayer por la cámara de la entrada"?

1. Menú → **Explore**.
2. Filtra por tipo de objeto (`person`, `car`, `dog`, `cat`), cámara y fecha.
3. Verás las miniaturas de cada detección; clic para reproducir.

## 3.4 Guardar un clip en tu PC — **Export**

⚠️ **Hazlo pronto**: por el bucle de disco, lo antiguo se borra solo. Si algo es importante, expórtalo el mismo día.

**Desde un evento (lo más rápido):**
1. En **Review**, clic **derecho** sobre el evento (en móvil: mantener pulsado).
2. Elige **Export**.

**Un rango de tiempo exacto:**
1. Entra en la cámara → **History** → botón **Export** (flecha hacia abajo).
2. Elige hora de inicio y fin → **Export**.

**Descargar el archivo:**
1. Menú → sección **Export**.
2. Ahí están todos tus clips exportados → botón de **descarga** → se guarda como `.mp4` en tu PC (se puede ver con cualquier reproductor).

## 3.5 Acceder a los archivos directamente (avanzado)

Las grabaciones son archivos `.mp4` normales guardados así:
```
recordings/2026-07-26/15/cam1/00.00.mp4
           └fecha      └hora └cámara └minuto
```
- En el PC de pruebas: carpeta `storage/recordings/` del proyecto.
- En Synology: `/volumeUSB1/usbshare/cctv/recordings/` (visible desde File Station).

> ⏰ Las carpetas usan hora **UTC** (en Chile: resta 4 horas en invierno / 3 en verano).
> Para uso normal, usa siempre el dashboard — ya muestra la hora local correcta.

---

## Chuleta final

| Quiero… | Hago… |
|---|---|
| Ver las cámaras en vivo | http://localhost:5000 |
| Ver qué pasó hoy | Dashboard → **Review** |
| Ver una hora concreta | Clic en cámara → **History** → línea de tiempo |
| Guardar un video | Clic derecho en evento → **Export** → descargar en sección Export |
| Agregar cámara | Editar `config/config.yml` (IP) → `docker compose restart frigate` |
| Cambiar disco de grabación | Editar volumen en `docker-compose.yml` → `docker compose up -d` |
| Ajustar el bucle de borrado | Editar `.env` (JANITOR_*) → `docker compose up -d` |
| Ver estado del disco | Dashboard → ⚙️ System → Storage |
| Ver el bucle actuando | `docker compose logs -f disk-janitor` |

*ONVIFRec — Manual práctico v2. Proyecto: https://github.com/kokoro-kun-1/nvr*
