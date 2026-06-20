#!/usr/bin/env bash
# Launch the project with the verified USB headset microphone.
export ASSISTANT_MICROPHONE_INDEX=1
exec python main.py "$@"
