# spec 09 5절. 단일 컨테이너: server + 빌드된 web + .glb (D-33). root로 실행한다(D-34).
# 빌드: docker build --build-arg GIT_COMMIT=$(git rev-parse HEAD) -t factory-simulator:local .

FROM node:22-bookworm-slim AS web
WORKDIR /src/web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ARG GIT_COMMIT=unknown
ENV GIT_COMMIT=${GIT_COMMIT} PYTHONUNBUFFERED=1 \
    FSIM_DEFAULT_CONFIG=/app/config/default.yaml \
    IMAGE_ROOT=/data WEB_DIST=/app/web MODELS_DIR=/app/models
WORKDIR /app
COPY server/requirements.txt server/requirements.txt
RUN pip install --no-cache-dir -r server/requirements.txt
COPY server/factory_simulator server/factory_simulator
COPY config config
COPY scripts scripts
COPY blender/exports/*.glb models/
COPY --from=web /src/web/dist web
ENV PYTHONPATH=/app/server
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/healthz').status==200 else 1)"
ENTRYPOINT ["python", "-m", "factory_simulator"]
CMD ["serve"]
