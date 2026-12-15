# Se construye desde la raíz del repositorio (workspace de pnpm):
#   docker build -f apps/web/Dockerfile .
FROM node:24-slim AS build
RUN npm install -g pnpm@10
WORKDIR /repo
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps/web/package.json apps/web/
RUN pnpm install --frozen-lockfile --filter web
COPY apps/web apps/web
RUN pnpm --filter web exec astro build \
 && pnpm --filter web deploy --prod --legacy /salida \
 && cp -r apps/web/dist /salida/dist

FROM node:24-slim
ENV NODE_ENV=production HOST=0.0.0.0 PORT=4321
WORKDIR /app
COPY --from=build --chown=node:node /salida ./
USER node
EXPOSE 4321
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD node -e "fetch('http://127.0.0.1:4321/favicon.svg').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["node", "dist/server/entry.mjs"]
