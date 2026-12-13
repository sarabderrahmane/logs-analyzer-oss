FROM node:20-alpine

WORKDIR /app

# Install dependencies first (cached layer).
# .npmrc carries `legacy-peer-deps=true` (Visx v3 peer-deps React ≤18 vs
# our React 19 — the dep itself is runtime-compatible, only the peer
# range is conservative).
COPY package.json .npmrc ./
RUN npm install

COPY tsconfig.json next.config.ts postcss.config.mjs ./
COPY src ./src
COPY public ./public

EXPOSE 3000
CMD ["npm", "run", "dev"]
