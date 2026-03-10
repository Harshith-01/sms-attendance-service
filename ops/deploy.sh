#!/usr/bin/env sh
set -eu

IMAGE_TAG=${1:-latest}

echo "Deploying timetable-attendance-service with tag: ${IMAGE_TAG}"
docker compose -f docker-compose.prod.yml pull
docker compose -f docker-compose.prod.yml up -d

echo "Deployment completed"
