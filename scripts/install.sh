#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SKILL_SRC="${REPO_ROOT}/skills/pdl-time"

SCOPE="global"
TARGET_DIR=""
AGENTS="all"
MODE="symlink"
DRY_RUN=0

usage() {
  cat <<'EOF'
Install pdl-time skill for Claude Code, Codex, Antigravity (agy), and GitHub Copilot.

Usage:
  ./scripts/install.sh [options]

Options:
  --scope global|project   Install globally (~/) or inside a project repo (default: global)
  --target <path>          Project repo path when --scope project (default: current directory)
  --agent <list>           Comma-separated: all, claude, codex, agy, copilot (default: all)
  --copy                   Copy files instead of creating symlinks
  --dry-run                Print planned operations without writing files
  -h, --help               Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --scope)
      if [[ $# -lt 2 || -z "${2}" ]]; then
        echo "Error: $1 requires a value" >&2
        usage >&2
        exit 1
      fi
      SCOPE="$2"
      shift 2
      ;;
    --target)
      if [[ $# -lt 2 || -z "${2}" ]]; then
        echo "Error: $1 requires a value" >&2
        usage >&2
        exit 1
      fi
      TARGET_DIR="$2"
      shift 2
      ;;
    --agent)
      if [[ $# -lt 2 || -z "${2}" ]]; then
        echo "Error: $1 requires a value" >&2
        usage >&2
        exit 1
      fi
      AGENTS="$2"
      shift 2
      ;;
    --copy)
      MODE="copy"
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ ! -f "${SKILL_SRC}/SKILL.md" ]]; then
  echo "Error: skill source not found at ${SKILL_SRC}" >&2
  exit 1
fi

if [[ "${SCOPE}" != "global" && "${SCOPE}" != "project" ]]; then
  echo "Error: --scope must be 'global' or 'project'" >&2
  exit 1
fi

if [[ "${SCOPE}" == "global" && -n "${TARGET_DIR}" ]]; then
  echo "Error: --target is only valid with --scope project" >&2
  exit 1
fi

validate_agents() {
  local list="$1"
  local -a tokens=() valid=()
  IFS=',' read -ra tokens <<< "${list}"
  local tok
  for tok in ${tokens[@]+"${tokens[@]}"}; do
    tok="${tok#"${tok%%[![:space:]]*}"}"
    tok="${tok%"${tok##*[![:space:]]}"}"
    if [[ -z "${tok}" ]]; then
      continue
    fi
    case "${tok}" in
      all|claude|codex|agy|copilot) valid+=("${tok}") ;;
      *)
        echo "Error: invalid agent '${tok}' in --agent; valid values: all, claude, codex, agy, copilot" >&2
        exit 1
        ;;
    esac
  done
  if [[ "${#valid[@]}" -eq 0 ]]; then
    echo "Error: no valid agent matched in --agent '${list}'" >&2
    exit 1
  fi
  local IFS=,
  AGENTS="$(echo "${valid[*]}")"
}

validate_agents "${AGENTS}"

if [[ "${SCOPE}" == "project" ]]; then
  TARGET_DIR="${TARGET_DIR:-$(pwd)}"
  if [[ -d "${TARGET_DIR}" ]]; then
    TARGET_DIR="$(cd "${TARGET_DIR}" && pwd)"
  elif [[ "${TARGET_DIR}" != /* ]]; then
    TARGET_DIR="$(pwd)/${TARGET_DIR}"
  fi
fi

install_into() {
  local dest="$1"
  local parent
  parent="$(dirname "${dest}")"

  if [[ "${DRY_RUN}" -eq 1 ]]; then
    echo "[dry-run] ${MODE}: ${SKILL_SRC} -> ${dest}"
    return 0
  fi

  mkdir -p "${parent}"
  if [[ -L "${dest}" || -e "${dest}" ]]; then
    rm -rf "${dest}"
  fi

  if [[ "${MODE}" == "copy" ]]; then
    cp -R "${SKILL_SRC}" "${dest}"
    find "${dest}" -type d -name "__pycache__" -exec rm -rf {} +
    find "${dest}" -type f \( -name "*.pyc" -o -name "*.pyo" -o -name ".DS_Store" \) -delete
  else
    ln -s "${SKILL_SRC}" "${dest}"
  fi
  echo "Installed (${MODE}): ${dest}"
}

want_agent() {
  local needle="$1"
  [[ ",${AGENTS}," == *",all,"* || ",${AGENTS}," == *",${needle},"* ]]
}

if want_agent "codex" || want_agent "agy"; then
  if [[ "${SCOPE}" == "global" ]]; then
    install_into "${HOME}/.agents/skills/pdl-time"
  else
    install_into "${TARGET_DIR}/.agents/skills/pdl-time"
  fi
fi

if want_agent "claude"; then
  if [[ "${SCOPE}" == "global" ]]; then
    install_into "${HOME}/.claude/skills/pdl-time"
  else
    install_into "${TARGET_DIR}/.claude/skills/pdl-time"
  fi
fi

if want_agent "copilot"; then
  if [[ "${SCOPE}" == "global" ]]; then
    install_into "${HOME}/.copilot/skills/pdl-time"
  else
    install_into "${TARGET_DIR}/.github/skills/pdl-time"
  fi
fi
