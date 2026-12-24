# SVCPE Design AI - API. Build from the repository root:
#   docker build -f services/api/Dockerfile -t svcpe-api .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
# fonts for the drawing text (OpenSans is bundled with ezdxf; DejaVu covers the PDF calculation sheet)
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY packages/cad /srv/packages/cad
COPY services/api/requirements.txt /srv/services/api/requirements.txt
RUN pip install --no-cache-dir -r /srv/services/api/requirements.txt
COPY services/api/app /srv/services/api/app
WORKDIR /srv/services/api
RUN useradd --system --uid 10001 svcpe && chown -R svcpe /srv
USER svcpe
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"
# one worker per container; scale with containers (the per-chat run lease is in Postgres)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
