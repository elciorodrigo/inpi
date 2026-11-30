FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/srv/app \
    PORT=8000 \
    TZ=America/Sao_Paulo

WORKDIR /srv

COPY app/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt \
    && useradd --create-home --uid 1000 inpi \
    && mkdir -p /srv/saida/whatsapp \
    && chown -R inpi:inpi /srv

COPY app/inpi_marcas /srv/app/inpi_marcas
COPY whatsapp /srv/whatsapp

USER inpi
WORKDIR /srv/whatsapp
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

CMD ["python", "servidor.py"]
