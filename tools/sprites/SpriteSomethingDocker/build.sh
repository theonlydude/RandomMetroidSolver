#!/bin/bash

which podman >/dev/null || {
    echo "podman missing, can't build"
    exit 1
}

echo "building image..."
podman build -t spritesomething:1.70-flo .
