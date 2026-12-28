FROM node:24-alpine AS frontend
WORKDIR /source
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/index.html frontend/tsconfig.json ./
COPY frontend/src ./src
COPY frontend/public ./public
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    SWING_DATA_DIR=/data SWING_BACKUP_DIR=/backups
WORKDIR /app
COPY backend/requirements.txt ./backend/
RUN python -m pip install --no-cache-dir --require-hashes --only-binary=:all: -r backend/requirements.txt \
    && groupadd --gid 10001 swingdesk \
    && useradd -r --no-create-home --uid 10001 --gid 10001 swingdesk \
    && install -d -m 0700 -o swingdesk -g swingdesk /data /backups
COPY backend/*.py ./backend/
COPY data/nifty500.csv ./data/
COPY --from=frontend /source/dist ./frontend/dist
USER 10001:10001
CMD ["python", "-m", "backend.production"]
