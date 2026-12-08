# Self-contained dev image: source and deps are baked in at build time.
# docker-compose bind-mounts are not possible here (project lives on an
# NTFS/FUSE drive the Docker Desktop VM cannot see), so live reload is
# provided by `docker compose watch` syncing files into the container.
FROM node:22-slim

ENV NEXT_TELEMETRY_DISABLED=1

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY . .

EXPOSE 3000

CMD ["npm", "run", "dev"]
