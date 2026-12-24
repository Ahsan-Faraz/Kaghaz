#!/usr/bin/env bash
# Sets up and starts Kaghaz on macOS and Linux. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"
model=qwen3:8b

stop() { printf '\n%s\n' "$1" >&2; exit 1; }
step() { printf '\n%s\n' "$1"; }
hex() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }

# Every password in .env.example gets its own random value. An existing .env is never touched.
write_env() {
  local app ingest redis fernet
  app=$(hex) ingest=$(hex) redis=$(hex)
  fernet=$(head -c 32 /dev/urandom | base64 | tr -d '\n' | tr '+/' '-_')  # URL-safe base64
  umask 077
  sed -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(hex)|" \
      -e "s|^KAGHAZ_OWNER_DB_PASSWORD=.*|KAGHAZ_OWNER_DB_PASSWORD=$(hex)|" \
      -e "s|^KAGHAZ_APP_DB_PASSWORD=.*|KAGHAZ_APP_DB_PASSWORD=$app|" \
      -e "s|^KAGHAZ_INGEST_DB_PASSWORD=.*|KAGHAZ_INGEST_DB_PASSWORD=$ingest|" \
      -e "s|^REDIS_PASSWORD=.*|REDIS_PASSWORD=$redis|" \
      -e "s|^KAGHAZ_JWT_SECRET=.*|KAGHAZ_JWT_SECRET=$(hex)|" \
      -e "s|^KAGHAZ_PII_ENCRYPTION_KEYS=.*|KAGHAZ_PII_ENCRYPTION_KEYS=$fernet|" \
      -e "s|kaghaz_app:change-me@|kaghaz_app:$app@|" \
      -e "s|kaghaz_ingest:change-me@|kaghaz_ingest:$ingest@|" \
      -e "s|redis://:change-me@|redis://:$redis@|" .env.example > .env.new
  if [ "$(uname -s)" = Linux ]; then
    # Containers can't reach Ollama on a Linux host by default, so it runs in one too.
    sed -i -e 's|^KAGHAZ_OLLAMA_BASE_URL=.*|KAGHAZ_OLLAMA_BASE_URL=http://ollama:11434|' .env.new
    echo 'COMPOSE_PROFILES=llm' >> .env.new
  fi
  mv .env.new .env
}

command -v docker >/dev/null || stop "Docker is missing. Install it from https://www.docker.com, then run ./start.sh again."
docker info >/dev/null 2>&1 || stop "Docker isn't running. Start it, then run ./start.sh again."
if [ ! -f .env ]; then
  write_env
  echo "Wrote .env with new random passwords."
fi

step "1 of 4  Getting the language model (5.2 GB the first time)"
if grep -q '^COMPOSE_PROFILES=llm' .env; then
  docker compose up -d --wait ollama
  docker compose exec -T ollama ollama show "$model" >/dev/null 2>&1 || docker compose exec ollama ollama pull "$model"
else
  command -v ollama >/dev/null || stop "Ollama is missing. Install it from https://ollama.com, then run ./start.sh again."
  ollama list >/dev/null 2>&1 || stop "Ollama isn't running. Open Ollama, then run ./start.sh again."
  ollama show "$model" >/dev/null 2>&1 || ollama pull "$model"
fi
step "2 of 4  Building the app (several minutes the first time)"
docker compose build api web
step "3 of 4  Loading the law and the search models (about 5 GB the first time)"
docker compose run --rm setup
step "4 of 4  Starting"
docker compose up -d --wait --wait-timeout 600 db redis api web
printf '\nKaghaz is ready: http://localhost:3000\n'
echo "To stop it: docker compose stop. To start it again: docker compose up -d"
