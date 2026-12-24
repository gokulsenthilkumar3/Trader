FROM node:22-alpine

WORKDIR /app

RUN corepack enable

COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY . .

ARG TRADEBRIDGE_BACKEND_URL=http://api:8000
ENV TRADEBRIDGE_BACKEND_URL=${TRADEBRIDGE_BACKEND_URL}

RUN pnpm build

EXPOSE 3000

CMD ["pnpm", "start"]
