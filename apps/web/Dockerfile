FROM node:22-alpine AS build
WORKDIR /app
# NEXT_PUBLIC_* é incorporado ao bundle NO BUILD; em runtime já não tem efeito.
# O valor precisa ser alcançável pelo NAVEGADOR (host), não pela rede interna do Compose.
ARG NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:22-alpine
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /app/.next/standalone ./
COPY --from=build /app/.next/static ./.next/static
EXPOSE 3000
CMD ["node", "server.js"]
