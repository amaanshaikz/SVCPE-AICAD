# SVCPE Design AI - web. Build from apps/web:
#   docker build -t svcpe-web apps/web
FROM node:22-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:22-slim
ENV NODE_ENV=production
WORKDIR /app
COPY --from=build /app/package.json /app/package-lock.json ./
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/.next ./.next
USER node
EXPOSE 3000
# API_URL: where the FastAPI service answers, e.g. http://api:8000 (the browser only talks to this server)
CMD ["npx", "next", "start", "-p", "3000"]
