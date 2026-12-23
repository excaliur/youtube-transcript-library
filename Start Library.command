#!/bin/zsh
cd "${0:A:h}"   # the real folder, even when opened through a shortcut
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
for tool in python3 yt-dlp; do
  if ! command -v $tool >/dev/null; then
    echo "$tool is missing. See the Install section in README.md, then open this again."
    exit 1
  fi
done
exec python3 app.py "$@"
