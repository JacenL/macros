#!/bin/zsh
# Double-click to open Macros from the source folder (developers). It runs
# with Terminal's permissions; the packaged Macros.app has its own.
cd "$(dirname "$0")" || exit 1
exec ./.venv/bin/python -m macros.app "$@"
