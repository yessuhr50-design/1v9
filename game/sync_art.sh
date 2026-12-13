#!/usr/bin/env bash
# Copy exported art from ../art into the Godot project (re-run after rebuilding art).
set -euo pipefail
cd "$(dirname "$0")"
cp ../art/characters/body/contestant.glb assets/characters/
cp ../art/characters/cosmetics/*.glb assets/cosmetics/
cp ../art/characters/faces/*.png assets/faces/
cp ../art/hub/hub.glb assets/hub/
echo "art synced"
