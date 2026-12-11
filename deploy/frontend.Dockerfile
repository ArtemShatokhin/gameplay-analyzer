# Build the UI on Node 22 (the LTS line used locally), then serve it from nginx's stable line, which also forwards
# /api to the API so the browser talks to one origin.
FROM node:22.23.5-alpine AS build
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM nginx:1.30.8-alpine
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /ui/dist /usr/share/nginx/html
