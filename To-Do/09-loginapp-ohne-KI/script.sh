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

build_dev(){
    docker build -f Dockerfile --target dev -t "$FA_IMAGE" .
}

run_dev(){
    network || return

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

redis_shell() {
    docker exec -it "$REDIS_CONTAINER" sh
}

redis_cli() {
    docker exec -it "$REDIS_CONTAINER" redis-cli -p "$REDIS_PORT"
}

# Mailpit (previous setup)
# run_mailpit() {
#     network || return 1
#     if [ "$(docker ps -q -f "name=^${MAIL_CONTAINER}$")" ]; then
#         echo ">>> $MAIL_CONTAINER already running"
#         return 0
#     fi
#
#     docker run -d --rm --name "$MAIL_CONTAINER" \
#         --network "$NETWORK" \
#         -e MP_SMTP_BIND_ADDR="0.0.0.0:${MAIL_SMTP_PORT}" \
#         -p "127.0.0.1:${MAIL_PORT}:8025" "$MAIL_IMAGE" >/dev/null || return 1
#     echo ">>> Local inbox at http://127.0.0.1:$MAIL_PORT"
# }

# RustMail captures password reset emails in memory on the Docker network.
run_mail() {
    network || return 1
    if [ "$(docker ps -q -f "name=^${MAIL_CONTAINER}$")" ]; then
        echo ">>> $MAIL_CONTAINER already running"
        return 0
    fi

    docker run -d --rm --name "$MAIL_CONTAINER" \
        --network "$NETWORK" \
        -e RUSTMAIL_SMTP_PORT="$MAIL_SMTP_PORT" \
        -e RUSTMAIL_EPHEMERAL=true \
        -p "127.0.0.1:${MAIL_PORT}:8025" "$MAIL_IMAGE" >/dev/null || return 1
    echo ">>> Local inbox at http://127.0.0.1:$MAIL_PORT"
}

run_all() {
    if ! docker image inspect -- "$FA_IMAGE" >/dev/null 2>&1; then
        echo ">>> Building $FA_IMAGE"
        build_dev || return 1
    fi

    run_db || return 1
    run_redis || return 1
    # run_mailpit || return 1
    run_mail || return 1
    run_dev
}

stop_all() {
    local running container
    running=$(docker container ls --format '{{.Names}}') || return 1

    for container in "$FA_CONTAINER" "$MAIL_CONTAINER" "$REDIS_CONTAINER" "$PG_CONTAINER"; do
        if grep -Fxq -- "$container" <<< "$running"; then
            docker container stop -- "$container" || return 1
        fi
    done
}

# Deletes the data stored in the project's PostgreSQL and Redis volumes.
clean_all() {
    stop_all || return 1

    local containers container volume image
    containers=$(docker container ls --all --format '{{.Names}}') || return 1
    for container in "$FA_CONTAINER" "$MAIL_CONTAINER" "$REDIS_CONTAINER" "$PG_CONTAINER"; do
        if grep -Fxq -- "$container" <<< "$containers"; then
            docker container rm -- "$container" || return 1
        fi
    done

    if docker network inspect -- "$NETWORK" >/dev/null 2>&1; then
        docker network rm -- "$NETWORK" || return 1
    fi

    for volume in "$PG_VOL" "$REDIS_VOL"; do
        if docker volume inspect -- "$volume" >/dev/null 2>&1; then
            docker volume rm -- "$volume" || return 1
        fi
    done

    for image in "$FA_IMAGE" "$PG_IMAGE" "$REDIS_IMAGE" "$MAIL_IMAGE"; do
        if docker image inspect -- "$image" >/dev/null 2>&1; then
            docker image rm -- "$image" || return 1
        fi
    done
}

"$@"
