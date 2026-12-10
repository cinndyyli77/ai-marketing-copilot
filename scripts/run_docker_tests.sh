#!/usr/bin/env bash
# Build the image, start the container, run the end-to-end API tests, save the evidence.
# Usage (from the repository root):  bash scripts/run_docker_tests.sh
set -euo pipefail

IMAGE=ai-marketing-copilot
CONTAINER=marketing-copilot
PORT=${PORT:-8000}
mkdir -p test_results

echo "== 1/4 Building Docker image =="
start=$(date +%s)
docker build -t "$IMAGE" . 2>&1 | tee test_results/docker_build.log
build_seconds=$(( $(date +%s) - start ))

echo "== 2/4 Starting container =="
docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
if [ -f .env ]; then
  docker run -d --name "$CONTAINER" -p "$PORT:8000" --env-file .env "$IMAGE"
else
  echo "No .env file: starting without a Groq key (sample briefs answered from cached plans)."
  docker run -d --name "$CONTAINER" -p "$PORT:8000" "$IMAGE"
fi

echo "Waiting for the API..."
for i in $(seq 1 60); do
  if curl -fs "http://localhost:$PORT/health" >/dev/null 2>&1; then break; fi
  sleep 1
done
startup_seconds=$i

echo "== 3/4 Running end-to-end tests =="
set +e
python3 scripts/api_smoke_test.py --base-url "http://localhost:$PORT" "$@"
tests_exit=$?
set -e

echo "== 4/4 Saving Docker evidence =="
{
  echo "Image: $IMAGE"
  echo "Build time (s): $build_seconds"
  echo "Image size: $(docker image inspect "$IMAGE" --format '{{.Size}}' | awk '{printf "%.0f MB", $1/1000000}')"
  echo "Seconds until /health answered: $startup_seconds"
  echo "Container health: $(docker inspect "$CONTAINER" --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}n/a{{end}}')"
  echo
  docker ps --filter "name=$CONTAINER"
} | tee test_results/docker_run.txt
docker logs "$CONTAINER" > test_results/container.log 2>&1

echo
echo "Done. The container is still running for screenshots:"
echo "  http://localhost:$PORT/docs"
echo "Stop it with:  docker stop $CONTAINER"
exit $tests_exit
