#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

# Streamlit needs Python 3.10 or newer; the python3 bundled with Xcode is 3.9.
is_supported() {
  "$1" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1
}

find_python() {
  local version dir
  for version in 3.13 3.12 3.11 3.14 3.10; do
    for dir in "" /opt/homebrew/bin/ /usr/local/bin/ "/Library/Frameworks/Python.framework/Versions/$version/bin/"; do
      if is_supported "${dir}python$version"; then
        echo "${dir}python$version"
        return 0
      fi
    done
  done
  if is_supported python3; then
    echo python3
    return 0
  fi
  return 1
}

if ! is_supported .venv/bin/python; then
  if PYTHON="$(find_python)"; then
    echo "Creating .venv with $("$PYTHON" --version)"
    "$PYTHON" -m venv --clear .venv
  else
    # No suitable Python here: use uv to download one for this user (no admin rights needed).
    echo "No Python 3.10+ found. Downloading Python 3.12..."
    BOOTSTRAP="$(mktemp -d)"
    trap 'rm -rf "$BOOTSTRAP"' EXIT
    python3 -m venv "$BOOTSTRAP/venv"
    "$BOOTSTRAP/venv/bin/python" -m pip install --quiet uv
    "$BOOTSTRAP/venv/bin/uv" venv --clear --seed --python 3.12 .venv
  fi
fi

source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run app.py
