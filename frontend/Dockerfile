# EcoCan CRM – Weboberfläche (Dienst `web` in docker-compose.yml) [T-02] [T-03]
# Stufe 1: Frontend bauen
FROM node:24-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# Stufe 2: Caddy liefert die SPA aus und leitet /api an den Dienst `api` weiter
FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
EXPOSE 80
