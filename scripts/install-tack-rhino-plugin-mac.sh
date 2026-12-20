#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
RHINO_VERSION="8"
RHINO_PROJECT="$REPO_ROOT/tack.rhproj"
PROJECT_DATA_EXTRACTOR="$REPO_ROOT/utilities/ProjectDataExtractor/ProjectDataExtractor.csproj"
PLUGIN_NAME="Tack"
MODE="development"
CONFIGURATION=""

usage() {
  cat <<'EOF'
Usage: scripts/install-tack-rhino-plugin-mac.sh [--mode development|production] [--configuration Debug|Release] [--rhino-version 8|9]

Generates Tack's native Rhino commands, applies its stable C# panel and
persistence extension, and installs one mutually exclusive plug-in bundle.

Development mode reads Tack Python and panel command files from this checkout.
Production mode packages a Tack Python snapshot and uses native commands.

--rhino-version selects which installed Rhino (8 or 9) to generate, build,
and install against. Defaults to 8.

EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode)
      MODE="${2:-}"
      shift 2
      ;;
    --configuration)
      CONFIGURATION="${2:-}"
      shift 2
      ;;
    --rhino-version)
      RHINO_VERSION="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ "$MODE" != "development" && "$MODE" != "production" ]]; then
  echo "Mode must be development or production." >&2
  exit 2
fi
if [[ "$RHINO_VERSION" != "8" && "$RHINO_VERSION" != "9" ]]; then
  echo "Rhino version must be 8 or 9." >&2
  exit 2
fi
if [[ "$OSTYPE" != darwin* ]]; then
  echo "This installer targets Rhino for macOS." >&2
  exit 1
fi

RHINOCODE="${RHINOCODE:-/Applications/Rhino $RHINO_VERSION.app/Contents/Resources/bin/rhinocode}"
GENERATED_ROOT="$REPO_ROOT/build/rh$RHINO_VERSION"
GENERATED_PROJECT="$GENERATED_ROOT/src/Tack/Tack.csproj"
GENERATED_PLUGIN="$GENERATED_ROOT/Tack.rhp"
MAC_PLUGINS_DIR="${RHINO_MAC_PLUGINS_DIR:-$HOME/Library/Application Support/McNeel/Rhinoceros/$RHINO_VERSION.0/MacPlugIns}"
INSTALL_DIR="$MAC_PLUGINS_DIR/$PLUGIN_NAME.rhp"

if [[ ! -x "$RHINOCODE" ]]; then
  echo "RhinoCode CLI was not found: $RHINOCODE" >&2
  exit 1
fi
if [[ -z "$CONFIGURATION" ]]; then
  CONFIGURATION=$([[ "$MODE" == development ]] && echo Debug || echo Release)
fi

PLUGIN_FILE="$GENERATED_ROOT/src/$PLUGIN_NAME/bin/$CONFIGURATION/net48/$PLUGIN_NAME.rhp"

rm -rf "$GENERATED_ROOT"
echo "Generating native Python commands from $RHINO_PROJECT..."
"$RHINOCODE" project build "$RHINO_PROJECT" \
  --buildpath "$REPO_ROOT/build" \
  --buildtarget "$RHINO_VERSION.*"

dotnet run --project "$PROJECT_DATA_EXTRACTOR" -- \
  "$GENERATED_PLUGIN" \
  "$(dirname "$GENERATED_PROJECT")/Plugin.Data.resources"
uv run "$SCRIPT_DIR/prepare-tack-script-plugin.py" "rh$RHINO_VERSION"

echo "Building $PLUGIN_NAME ($CONFIGURATION)..."
dotnet build "$GENERATED_PROJECT" -c "$CONFIGURATION"
if [[ ! -f "$PLUGIN_FILE" ]]; then
  echo "Build succeeded, but the plug-in was not found: $PLUGIN_FILE" >&2
  exit 1
fi

rm -rf "$INSTALL_DIR"
mkdir -p "$INSTALL_DIR"
cp "$PLUGIN_FILE" "$INSTALL_DIR/"

if [[ "$MODE" == development ]]; then
  printf '%s\n' "$REPO_ROOT" > "$INSTALL_DIR/development-python-root.txt"
else
  mkdir -p "$INSTALL_DIR/Python"
  cp -R "$REPO_ROOT/tack" "$INSTALL_DIR/Python/"
  find "$INSTALL_DIR/Python" -type d -name __pycache__ -prune -exec rm -rf {} +
  find "$INSTALL_DIR/Python" -type f -name '*.py[co]' -delete
fi

cat <<EOF
Installed Tack in $MODE mode:
  $INSTALL_DIR

Generated commands:
  TackAdd
  TackShow
  TackHide
  TackClear
  ResetMoveableTacks
  TackSettings

Restart Rhino to load this build or switch modes.
EOF
