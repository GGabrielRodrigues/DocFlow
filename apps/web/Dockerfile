# Etapa 1: Build da aplicação React + Vite
FROM node:22-alpine AS builder

WORKDIR /app

# Copia os arquivos de manifesto de dependências
COPY package.json package-lock.json ./

# Instala as dependências de forma determinística
RUN npm ci

# Variáveis públicas do Vite, embutidas no bundle no momento do build.
# VITE_API_BASE_URL é só a origem da API (sem /api/v1).
ARG VITE_API_BASE_URL=http://localhost:8000
ARG VITE_APP_ENV=production
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL \
    VITE_APP_ENV=$VITE_APP_ENV

# Copia o restante do código-fonte e gera a build de produção
COPY . .
RUN npm run build

# Etapa 2: Servidor web leve (Nginx) para servir os arquivos estáticos
FROM nginx:alpine AS runner

# Configuração SPA (redireciona rotas para o index.html)
RUN printf 'server {\n\
    listen 80;\n\
    server_name _;\n\
    root /usr/share/nginx/html;\n\
    index index.html;\n\
\n\
    location / {\n\
        try_files $uri $uri/ /index.html;\n\
    }\n\
}\n' > /etc/nginx/conf.d/default.conf

# Copia os artefatos compilados da etapa de build
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
