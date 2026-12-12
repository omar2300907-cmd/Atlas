#!/usr/bin/env bash
# Fast live updater on the Azure VM (preserves SQLite database, .env secrets & live MLOps JSON!)
set -euo pipefail

APP_DIR="/home/azureuser/Atlas"
BACKUP_DIR="/tmp/atlas_runtime_json_backup"
cd "$APP_DIR"

echo "[ATLAS Update] Preserving live VM-mutated MLOps status JSON before fast-forward pull..."
mkdir -p "$BACKUP_DIR"
RUNTIME_JSONS=(
  "results/early_warning/mlops_status.json"
  "results/early_warning/chronic_hardship_latest.json"
  "results/early_warning/globe_history_2000_2026.json"
)
for f in "${RUNTIME_JSONS[@]}"; do
  if [ -f "$f" ]; then
    cp -f "$f" "$BACKUP_DIR/$(basename "$f")"
    git checkout -- "$f" 2>/dev/null || true
  fi
done

echo "[ATLAS Update] Pulling latest main from GitHub..."
git pull --ff-only origin main

# Restore freshest live VM MLOps status timestamp if present
if [ -f "$BACKUP_DIR/mlops_status.json" ]; then
  cp -f "$BACKUP_DIR/mlops_status.json" "results/early_warning/mlops_status.json"
fi

source .venv/bin/activate
pip install -q -r requirements-hf.txt
python manage.py migrate --noinput
python manage.py collectstatic --noinput

echo "[ATLAS Update] Restarting Gunicorn..."
sudo systemctl restart atlas-web.service
sudo systemctl is-active --quiet atlas-web.service && echo "[OK] ATLAS is live and running!"
