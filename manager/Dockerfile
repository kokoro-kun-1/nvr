FROM python:3.12-slim

# ffmpeg (ffprobe) para probar streams RTSP + docker CLI para reiniciar Frigate
RUN apt-get update && \
    apt-get install -y --no-install-recommends ffmpeg docker.io && \
    rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir flask ruamel.yaml

WORKDIR /app
COPY app.py index.html /app/

EXPOSE 5001
CMD ["python3", "app.py"]
