#!/usr/bin/env bash
set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROFILES_SRC="$PROJECT_DIR/pg_profiles"
PROFILES_DST="/opt/homebrew/var/postgresql@15/profiles"

PROFILE_NAME="$1"

if [ -z "$PROFILE_NAME" ]; then
  echo "Использование: $0 <oltp|olap|write_heavy|high_contention|hybrid|batch_etl|read_optimized|mixed_api>"
  exit 1
fi

SRC_FILE="$PROFILES_SRC/${PROFILE_NAME}.conf"
DST_FILE="$PROFILES_DST/active_profile.conf"

if [ ! -f "$SRC_FILE" ]; then
  echo "Профиль $PROFILE_NAME не найден в проекте: $SRC_FILE"
  exit 1
fi

mkdir -p "$PROFILES_DST"
cp "$SRC_FILE" "$DST_FILE"

echo "Профиль $PROFILE_NAME активирован (скопирован в $DST_FILE)."
echo "Важно: Postgres нужно либо перезапустить, либо сделать pg_reload_conf()."
