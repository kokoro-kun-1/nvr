#!/usr/bin/env python3
# ==============================================================================
# discover-cams.py — Descubridor de cámaras ONVIF (incl. XMEye) para ONVIFRec
# ==============================================================================
# Qué hace:
#   1. WS-Discovery (multicast 239.255.255.250:3702) para encontrar dispositivos
#      ONVIF en la red local.
#   2. (Opcional) Escaneo de puertos RTSP/ONVIF en un rango de IPs.
#   3. Prueba los formatos de URL RTSP típicos de XMEye y detecta cuál responde.
#   4. Genera el bloque go2rtc + cameras listo para pegar en config/config.yml.
#
# Uso:
#   python3 discover-cams.py                          # WS-Discovery
#   python3 discover-cams.py --scan 192.168.1.0/24    # escaneo por rango
#   python3 discover-cams.py --scan 192.168.1.0/24 --user admin --password xxx --probe
#   python3 discover-cams.py --hosts 192.168.1.101,192.168.1.102 --user admin --password xxx --probe
#
# Sin dependencias externas obligatorias (usa sockets stdlib). Para probar RTSP
# de verdad usa ffprobe si está disponible (--probe).
# ==============================================================================

import argparse
import ipaddress
import re
import socket
import struct
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed

WS_DISCOVERY_ADDR = "239.255.255.250"
WS_DISCOVERY_PORT = 3702

# Plantillas de URL RTSP conocidas. {u}=user {p}=pass {ip}=ip {port}=puerto {ch}=canal
RTSP_TEMPLATES = [
    # XMEye / chipset XM (DVRIP) — el más común en cámaras chinas genéricas
    "rtsp://{u}:{p}@{ip}:{port}/user={u}&password={p}&channel={ch}&stream=0.sdp",
    "rtsp://{u}:{p}@{ip}:{port}/user={u}&password={p}&channel={ch}&stream=1.sdp",
    # Dahua / Amcrest style
    "rtsp://{u}:{p}@{ip}:{port}/cam/realmonitor?channel={ch}&subtype=0",
    "rtsp://{u}:{p}@{ip}:{port}/cam/realmonitor?channel={ch}&subtype=1",
    # Hikvision style
    "rtsp://{u}:{p}@{ip}:{port}/Streaming/Channels/{ch}01",
    "rtsp://{u}:{p}@{ip}:{port}/Streaming/Channels/{ch}02",
    # Genéricos
    "rtsp://{u}:{p}@{ip}:{port}/live/ch00_0",
    "rtsp://{u}:{p}@{ip}:{port}/11",
    "rtsp://{u}:{p}@{ip}:{port}/h264",
    "rtsp://{u}:{p}@{ip}:{port}/stream1",
    "rtsp://{u}:{p}@{ip}:{port}/onvif1",
]

WS_PROBE = """<?xml version="1.0" encoding="UTF-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"
    xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"
    xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"
    xmlns:dn="http://www.onvif.org/ver10/network/wsdl">
  <e:Header>
    <w:MessageID>uuid:{msg_id}</w:MessageID>
    <w:To e:mustUnderstand="true">urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>
    <w:Action e:mustUnderstand="true">http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action>
  </e:Header>
  <e:Body>
    <d:Probe>
      <d:Types>dn:NetworkVideoTransmitter</d:Types>
    </d:Probe>
  </e:Body>
</e:Envelope>"""


def ws_discover(timeout=4):
    """WS-Discovery multicast. Devuelve lista de IPs ONVIF encontradas."""
    print(f"[*] WS-Discovery en {WS_DISCOVERY_ADDR}:{WS_DISCOVERY_PORT} (timeout {timeout}s)...")
    msg = WS_PROBE.format(msg_id=uuid.uuid4()).encode("utf-8")
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
    sock.settimeout(timeout)
    found = {}
    try:
        sock.sendto(msg, (WS_DISCOVERY_ADDR, WS_DISCOVERY_PORT))
        while True:
            try:
                data, addr = sock.recvfrom(65535)
            except socket.timeout:
                break
            ip = addr[0]
            text = data.decode("utf-8", "ignore")
            # extraer XAddrs (endpoint del servicio ONVIF)
            xaddrs = re.findall(r"http://([\d.]+)[:/]", text)
            svc = xaddrs[0] if xaddrs else ip
            found[ip] = svc
    finally:
        sock.close()
    for ip in found:
        print(f"    [+] ONVIF encontrado: {ip}")
    if not found:
        print("    [!] Ninguno por WS-Discovery (algunas XMEye no responden multicast; usa --scan).")
    return list(found.keys())


def port_open(ip, port, timeout=1.0):
    try:
        with socket.create_connection((str(ip), port), timeout=timeout):
            return True
    except OSError:
        return False


def scan_range(cidr, ports=(554, 8899, 80, 8000), workers=64):
    """Escanea un rango buscando hosts con puertos RTSP/ONVIF abiertos."""
    print(f"[*] Escaneando {cidr} en puertos {ports}...")
    net = ipaddress.ip_network(cidr, strict=False)
    hosts = [str(h) for h in net.hosts()]
    results = {}

    def check(ip):
        openp = [p for p in ports if port_open(ip, p)]
        return ip, openp

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for ip, openp in ex.map(check, hosts):
            if openp:
                results[ip] = openp
                print(f"    [+] {ip}  puertos abiertos: {openp}")
    if not results:
        print("    [!] No se encontraron hosts con puertos de cámara abiertos.")
    return results


def ffprobe_ok(url, timeout=8):
    """Devuelve True si ffprobe puede leer el stream."""
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-rtsp_transport", "tcp",
             "-select_streams", "v:0", "-show_entries", "stream=codec_name",
             "-of", "csv=p=0", "-timeout", str(timeout * 1000000), url],
            capture_output=True, text=True, timeout=timeout + 3,
        )
        return r.returncode == 0 and r.stdout.strip() != ""
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def probe_rtsp(ip, user, password, rtsp_port=554, channel=1):
    """Prueba las plantillas RTSP y devuelve (main_url, sub_url) que funcionen."""
    have_ffprobe = _has_ffprobe()
    if not have_ffprobe:
        print("    [!] ffprobe no disponible: se listarán URLs candidatas sin verificar.")
    main_url = sub_url = None
    for tpl in RTSP_TEMPLATES:
        url = tpl.format(u=user, p=password, ip=ip, port=rtsp_port, ch=channel)
        if have_ffprobe:
            ok = ffprobe_ok(url)
            status = "OK" if ok else "--"
            print(f"      [{status}] {url}")
            if ok and main_url is None:
                main_url = url
                # intentar el substream homólogo
                sub_candidate = url.replace("stream=0", "stream=1").replace("subtype=0", "subtype=1").replace("Channels/{}01".format(channel), "Channels/{}02".format(channel))
                if sub_candidate != url and ffprobe_ok(sub_candidate):
                    sub_url = sub_candidate
                break
        else:
            print(f"      [??] {url}")
            if main_url is None:
                main_url = url
    return main_url, sub_url


def _has_ffprobe():
    try:
        subprocess.run(["ffprobe", "-version"], capture_output=True, timeout=5)
        return True
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def emit_config(cams):
    """Imprime el bloque go2rtc + cameras para config.yml."""
    if not cams:
        print("\n[!] No hay cámaras confirmadas para generar config.")
        return
    print("\n" + "=" * 70)
    print("  BLOQUE PARA config/config.yml  (revisa y pega)")
    print("=" * 70)
    print("\ngo2rtc:\n  streams:")
    for i, c in enumerate(cams, 1):
        print(f"    cam{i}_main:\n      - \"{c['main']}\"")
        if c.get("sub"):
            print(f"    cam{i}_sub:\n      - \"{c['sub']}\"")
    print("\ncameras:")
    for i, c in enumerate(cams, 1):
        sub = f"cam{i}_sub" if c.get("sub") else f"cam{i}_main"
        print(f"""  cam{i}:
    ffmpeg:
      inputs:
        - path: rtsp://127.0.0.1:8554/cam{i}_main
          input_args: preset-rtsp-restream
          roles: [record, audio]
        - path: rtsp://127.0.0.1:8554/{sub}
          input_args: preset-rtsp-restream
          roles: [detect]
    detect:
      width: 640
      height: 480
      fps: 5""")
    print("\n[i] Sugerencia: reemplaza la contraseña por {FRIGATE_RTSP_PASSWORD} y")
    print("    ponla en tu archivo .env para no dejarla en texto plano.")


def main():
    ap = argparse.ArgumentParser(description="Descubridor de cámaras ONVIF/XMEye para ONVIFRec")
    ap.add_argument("--scan", metavar="CIDR", help="Escanear rango, ej. 192.168.1.0/24")
    ap.add_argument("--hosts", metavar="IPs", help="Lista de IPs separadas por coma")
    ap.add_argument("--user", default="admin", help="Usuario RTSP (def. admin)")
    ap.add_argument("--password", default="", help="Contraseña RTSP")
    ap.add_argument("--rtsp-port", type=int, default=554)
    ap.add_argument("--channel", type=int, default=1)
    ap.add_argument("--probe", action="store_true", help="Probar URLs RTSP con ffprobe")
    ap.add_argument("--timeout", type=int, default=4, help="Timeout WS-Discovery (s)")
    args = ap.parse_args()

    # 1) Determinar la lista de IPs candidatas
    if args.hosts:
        ips = [h.strip() for h in args.hosts.split(",") if h.strip()]
    elif args.scan:
        ips = list(scan_range(args.scan).keys())
    else:
        ips = ws_discover(timeout=args.timeout)

    if not ips:
        print("\n[!] No se encontraron cámaras. Prueba --scan 192.168.1.0/24 o revisa la red.")
        sys.exit(1)

    print(f"\n[*] {len(ips)} host(s) candidato(s): {', '.join(ips)}")

    # 2) Probar RTSP si se pide
    cams = []
    if args.probe:
        for ip in ips:
            print(f"\n[*] Probando RTSP en {ip} ...")
            main_url, sub_url = probe_rtsp(ip, args.user, args.password,
                                           args.rtsp_port, args.channel)
            if main_url:
                cams.append({"ip": ip, "main": main_url, "sub": sub_url})
                print(f"    [OK] {ip} -> stream principal detectado.")
            else:
                print(f"    [--] {ip} -> ninguna URL respondió (revisa user/pass).")
    else:
        # sin probe: emitir candidatas XMEye por defecto
        for ip in ips:
            main_url = RTSP_TEMPLATES[0].format(u=args.user, p=args.password,
                                                ip=ip, port=args.rtsp_port, ch=args.channel)
            sub_url = RTSP_TEMPLATES[1].format(u=args.user, p=args.password,
                                               ip=ip, port=args.rtsp_port, ch=args.channel)
            cams.append({"ip": ip, "main": main_url, "sub": sub_url})

    emit_config(cams)


if __name__ == "__main__":
    main()
