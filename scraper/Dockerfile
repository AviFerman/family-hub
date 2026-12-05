FROM node:22-slim
WORKDIR /app
COPY package.json ./
RUN npm install --omit=dev
COPY src ./src
USER node
ENV PORT=3100
EXPOSE 3100
CMD ["node", "src/server.js"]
