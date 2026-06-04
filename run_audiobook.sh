#!/bin/bash
# Runner for Audiobook → MP4 batch processing
# This runs as a standalone process, logging to a file for durability
# Usage: nohup bash /path/to/run_audiobook.sh &

LOG_FILE="/Users/xiaomi/A Brief History of Intelligence Evolution....Our Brains/processing.log"
PROJECT_DIR="/Users/xiaomi/A Brief History of Intelligence Evolution....Our Brains"
SKILL_DIR="/Users/xiaomi/.openclaw/workspace-main/skills/skill-gen-audiobook-mp4"

echo "====================================================" | tee -a "$LOG_FILE"
echo "$(date): Starting Audiobook → MP4 batch processing" | tee -a "$LOG_FILE"
echo "====================================================" | tee -a "$LOG_FILE"

cd "$SKILL_DIR"
python3 -u scripts/mp4_batch.py "$PROJECT_DIR" >> "$LOG_FILE" 2>&1

EXIT_CODE=$?
echo "====================================================" | tee -a "$LOG_FILE"
echo "$(date): Process finished with exit code $EXIT_CODE" | tee -a "$LOG_FILE"
echo "====================================================" | tee -a "$LOG_FILE"

exit $EXIT_CODE
