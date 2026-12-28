FROM node:24-alpine AS frontend
WORKDIR /source
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY index.html tsconfig.json ./
COPY src ./src
COPY public ./public
RUN npm run build

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    SWING_DATA_DIR=/data SWING_BACKUP_DIR=/backups
WORKDIR /app
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --require-hashes --only-binary=:all: -r requirements.txt \
    && groupadd --gid 10001 swingdesk \
    && useradd -r --no-create-home --uid 10001 --gid 10001 swingdesk \
    && install -d -m 0700 -o swingdesk -g swingdesk /data /backups
COPY market.py server.py production.py manage.py nifty50.csv ./
COPY --from=frontend /source/dist ./dist
USER 10001:10001
CMD ["python", "production.py"]
