# ---- build ----
FROM node:22-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# Empty string = same-origin /api (nginx reverse proxy). Set explicitly for
# separate public API hosts (e.g. https://api.example.com).
ARG VITE_API_BASE_URL=
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL

RUN npm run build

# ---- runtime ----
FROM nginx:1.27-alpine AS runtime

RUN apk add --no-cache gettext curl

COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY docker-entrypoint.sh /docker-entrypoint-custom.sh
COPY --from=build /app/dist /usr/share/nginx/html

RUN sed -i 's/\r$//' /docker-entrypoint-custom.sh \
    && chmod +x /docker-entrypoint-custom.sh

ENV PORT=80 \
    BACKEND_UPSTREAM=backend:8000 \
    NGINX_ENVSUBST_OUTPUT_DIR=/etc/nginx/conf.d

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT:-80}/" || exit 1

ENTRYPOINT ["/docker-entrypoint-custom.sh"]
CMD ["nginx", "-g", "daemon off;"]
