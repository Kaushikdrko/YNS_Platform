# The Firebase Auth emulator, in an image of its own because it needs Node 22.
# It needs no Java: only the other emulators do.
FROM node:22.23.5-slim@sha256:be979e5523c76fa4d5ca4ebd3099078f220aa47ec39c48ad5b5df9314debd6eb

# No questions and no usage reports.
ENV CI=true
WORKDIR /demo
RUN chown node:node /demo
USER node

COPY --chown=node:node package.json package-lock.json firebase.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund

CMD ["node_modules/.bin/firebase", "emulators:start", "--only", "auth", "--project", "demo-yns"]
