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

"$@"