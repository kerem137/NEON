# ============================================================================
# NEON Frontend — Multi-Stage Dockerfile
# Build: Node 22 slim | Serve: Nginx Alpine
# ============================================================================

# ---- Stage 1: Build SPA ----------------------------------------------------
FROM node:22-slim AS builder

WORKDIR /build

# Copy package files first for Docker layer caching
COPY package.json package-lock.json ./

# Use --legacy-peer-deps to resolve @tailwindcss/vite + vite@8 peer conflict
RUN npm ci --legacy-peer-deps --silent

COPY . .

# Vite build produces static assets in /build/dist
RUN npm run build

# ---- Stage 2: Serve via Nginx -----------------------------------------------
FROM nginx:1.27-alpine AS runtime

LABEL maintainer="NEON Team"
LABEL description="NEON Enterprise AI Proxy — Dashboard Frontend"

# Remove default nginx config
RUN rm -rf /etc/nginx/conf.d/default.conf /usr/share/nginx/html/*

# Custom nginx config for SPA + API proxy
COPY --from=builder /build/nginx.conf /etc/nginx/conf.d/default.conf

# Copy built assets
COPY --from=builder /build/dist /usr/share/nginx/html

# Non-root setup + install curl for healthcheck
RUN apk add --no-cache curl && \
    chown -R nginx:nginx /usr/share/nginx/html && \
    chown -R nginx:nginx /var/cache/nginx && \
    chown -R nginx:nginx /var/log/nginx && \
    touch /var/run/nginx.pid && \
    chown -R nginx:nginx /var/run/nginx.pid

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=3s --retries=3 --start-period=5s \
    CMD curl -sf http://localhost/health || exit 1

CMD ["nginx", "-g", "daemon off;"]
