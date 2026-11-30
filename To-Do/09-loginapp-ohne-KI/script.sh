#!/bin/bash
set -a
source .env || exit 1
set +a


network() {
    docker network inspect "$NETWORK" >/dev/null 2>&1 ||
        docker network create "$NETWORK"
}

run_db(){
    network || return
    # Optionally add -d to run the container in the background.
    # --env-file .env supplies the database settings from .env.
    docker run \
    --rm \
    --network "$NETWORK" \
    -p "${PG_PORT}:${PG_PORT}" \
    --env-file .env \
    -v "$PG_VOL":/var/lib/postgresql \
    --name "$PG_CONTAINER" \
    "$PG_IMAGE" -p "$PG_PORT"
}

psql_db(){
    docker exec -it "$PG_CONTAINER" \
        psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"
}

build_dev(){
    docker build -f Dockerfile --target dev -t "$FA_IMAGE" .
}

run_dev(){
    network || return
    docker run \
    --rm \
    --env-file .env \
    --network="$NETWORK" \
    -p "${FA_PORT}:${FA_PORT}" \
    -v "$(pwd -W):/app" \
    -e WATCHFILES_FORCE_POLLING=true \
    --name "$FA_CONTAINER" \
    "$FA_IMAGE"
}

"$@"
