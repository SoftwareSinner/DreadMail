#!/usr/bin/env sh
# Launcher: finds Python 3 and runs dreadmail. Extra flags are passed through.
#   ./run.sh            normal start
#   ./run.sh --quick    summon a mailbox and open the inbox
cd "$(dirname "$0")" || exit 1
for py in python3 python; do
  if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null; then
    exec "$py" dreadmail.py "$@"
  fi
done
echo "Python 3.8+ was not found."
echo "Install it, then run this again:"
echo "  Debian/Ubuntu/Kali: sudo apt install python3"
echo "  Fedora:             sudo dnf install python3"
echo "  Arch:               sudo pacman -S python"
echo "  macOS:              brew install python"
exit 1
