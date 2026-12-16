#!/bin/bash
set -a
source .env || exit 1
set +a



network(){
    if docker network inspect "$NETWORK" >/dev/null 2>&1; then
        echo ">>> $NETWORK exists"
    else
        docker network create "$NETWORK" >/dev/null || return 1
        echo ">>> $NETWORK created"
    fi
}



run_db(){
    network || return

    # Check whether the container is already running.
    if [ "$(docker ps -q -f "name=^${PG_CONTAINER}$")" ]; then
        echo ">>> $PG_CONTAINER already running"
    else
        # Create the container and check whether startup succeeds.
        if docker run \
            -d \
            --rm \
            --network "$NETWORK" \
            -p "${PG_PORT}:${PG_PORT}" \
            --env-file .env \
            -v "${PG_VOL}:/var/lib/postgresql" \
            --name "$PG_CONTAINER" \
            "$PG_IMAGE" -p "$PG_PORT" \
            >/dev/null
        then
            echo ">>> $PG_CONTAINER started"
        else
            echo ">>> $PG_CONTAINER failed to start"
            return 1
        fi
    fi

    # Check database readiness, with up to 15 attempts.
    echo ">>> Waiting for PostgreSQL..."
    local attempt
    for ((attempt=1; attempt<=15; attempt++)); do
        if docker exec "$PG_CONTAINER" \
            pg_isready -p "$PG_PORT" \
            -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
            >/dev/null 2>&1
        then
            echo ">>> PostgreSQL is ready"
            return 0
        fi
        sleep 1
    done

    echo ">>> PostgreSQL did not become ready; check docker logs"
    return 1
}

psql_db(){
    docker exec -it "$PG_CONTAINER" \
        psql -p "$PG_PORT" -U "$POSTGRES_USER" -d "$POSTGRES_DB"
}



run_redis(){
    network || return

    if [ "$(docker ps -q -f "name=^${REDIS_CONTAINER}$")" ]; then
        echo ">>> $REDIS_CONTAINER already running"
    else
        if docker run \
            -d \
            --rm \
            --network "$NETWORK" \
            -p "${REDIS_PORT}:${REDIS_PORT}" \
            -v "${REDIS_VOL}:/data" \
            --name "$REDIS_CONTAINER" \
            "$REDIS_IMAGE" \
            redis-server --port "$REDIS_PORT" --appendonly yes \
            >/dev/null
        then
            echo ">>> $REDIS_CONTAINER started"
        else
            echo ">>> $REDIS_CONTAINER failed to start"
            return 1
        fi
    fi

    echo ">>> Waiting for Redis..."
    local attempt
    for ((attempt=1; attempt<=15; attempt++)); do
        if [ "$(docker exec "$REDIS_CONTAINER" \
            redis-cli -p "$REDIS_PORT" ping 2>/dev/null)" = "PONG" ]; then
            echo ">>> $REDIS_CONTAINER is ready"
            return 0
        fi
        sleep 1
    done

    echo ">>> Redis did not become ready; check docker logs"
    return 1
}

redis_cli(){
    docker exec -it "$REDIS_CONTAINER" redis-cli -p "$REDIS_PORT"
}

redis_shell(){
    docker exec -it "$REDIS_CONTAINER" sh
}



build_dev(){
    docker build -f Dockerfile --target dev -t "$FA_IMAGE" .
}

run_dev(){
    network || return

    # Check whether the container is already running.
    if [ "$(docker ps -q -f "name=^${FA_CONTAINER}$")" ]; then
        echo ">>> $FA_CONTAINER already running"
        return 0
    fi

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