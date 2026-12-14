FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 PYTHONNOUSERSITE=1
WORKDIR /opt/fleet
COPY deploy/requirements.txt ./deploy/requirements.txt
RUN python -m pip install --disable-pip-version-check --no-cache-dir --no-deps \
      --only-binary=:all: --require-hashes -r deploy/requirements.txt \
    && install -d -o 10001 -g 10001 -m 0700 /var/lib/fleet-core/workspace

COPY LICENSE ./LICENSE
COPY deploy/wsgi.py ./deploy/wsgi.py
COPY fleet_core/__init__.py fleet_core/contracts.py fleet_core/device.py fleet_core/engine.py \
     fleet_core/prompts.py fleet_core/retrieval.py fleet_core/store.py fleet_core/webhost.py ./fleet_core/
COPY fleet_core/web/index.html fleet_core/web/model.js fleet_core/web/workspace.js \
     fleet_core/web/workspace.css fleet_core/web/shell.css ./fleet_core/web/

USER 10001:10001
EXPOSE 8788
HEALTHCHECK --interval=20s --timeout=5s --start-period=5s --retries=3 \
  CMD ["python", "-m", "deploy.wsgi", "--healthcheck"]
CMD ["python", "-m", "deploy.wsgi"]
