#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo "Jashore Phase 1 - playable browser prototype"
if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "Node.js LTS and npm are required. Install them from https://nodejs.org/en/download/"
  exit 1
fi
if [ ! -x node_modules/.bin/vite ]; then
  echo "Installing the exact locked dependencies. Internet is required once."
  npm ci
fi

echo "Starting the game on port 5173. Open http://localhost:5173"
npm run dev -- --port 5173 --strictPort
