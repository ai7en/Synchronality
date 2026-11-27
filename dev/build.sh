#!/bin/bash
# Сборка архива порта: ./dev/build.sh  ->  dist/RomSync.zip
set -e
cd "$(dirname "$0")/.."
mkdir -p dist
rm -f dist/RomSync.zip
find . -name __pycache__ -prune -exec rm -rf {} \; 2>/dev/null || true
rm -f romsync/log.txt romsync/launch.log romsync/history.json romsync/config.ini romsync/cloud.ini
zip -r -q dist/RomSync.zip "Rom Sync.sh" romsync
echo "dist/RomSync.zip готов"
