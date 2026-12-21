# ShineEye dashboard image for Azure Container Apps (Vercel does not use this file).
# Next.js "standalone" output: a small Node server with only the files it needs.
#
#   docker build -t shineeye-dashboard --build-arg SUPABASE_URL=https://<ref>.supabase.co dashboard
#   docker run -p 3000:3000 -e SUPABASE_URL=... -e SUPABASE_ANON_KEY=... shineeye-dashboard
#
# SUPABASE_URL is needed at build time too: the Content-Security-Policy, which allows images from
# the Supabase storage origin only, is fixed when Next builds. It is a public address, not a secret.
# The anon key is only read at run time and is never baked into the image.

FROM node:22-bookworm-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG SUPABASE_URL=""
RUN NEXT_OUTPUT=standalone SUPABASE_URL="$SUPABASE_URL" npm run build

FROM node:22-bookworm-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
WORKDIR /app
# Owned by the unprivileged node user so the ISR cache in .next/cache can be written.
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
