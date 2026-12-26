#!/bin/sh
# Antigravity CLI (agy) status line — hydro-style prompt rebuilt in pure sh.

# Recover from a stale/unmounted CWD (e.g. remounted external volume) before spawning tools.
pwd >/dev/null 2>&1 || cd "$HOME" 2>/dev/null || cd /

[ -d /opt/homebrew/bin ] && PATH="/opt/homebrew/bin:$PATH"
[ -d /usr/local/bin ] && PATH="/usr/local/bin:$PATH"
export PATH

input=$(cat)

# Single jq pass: scalar fields (1-8) + pre-formatted quota rows, avoiding awk/sed forks.
parsed=$(printf '%s' "$input" | jq -r '
  def fmt_rem($s):
    if ($s | type) != "number" then ""
    else
      ($s | round) as $d |
      if $d <= 0 then "now"
      elif $d >= 86400 then "\(($d / 86400) | floor)d"
      elif $d >= 3600 then "\(($d / 3600) | floor)h"
      else "\((($d % 3600) / 60) | floor)m"
      end
    end;
  def strip_model($name; $eff):
    if ($name | length) == 0 then ""
    else
      ($name | sub("[[:space:]]*\\([^()]*\\)[[:space:]]*$"; "")) as $s |
      (if ($s | length) > 0 then $s else $name end) as $base |
      if ($eff | length) > 0 then "\($base) (\($eff))" else $base end
    end;
  (.workspace.current_dir // .cwd // ""),
  (.vcs.branch // ""),
  (if ((.vcs.dirty == true) or ((.vcs.dirty | type) == "string" and (.vcs.dirty | length) > 0)) then "1" else "" end),
  strip_model(.model.display_name // .model.id // ""; .model.effort // ""),
  (
    (.context_window.used_percentage | numbers) // null
    | if . == null then ""
      else
        (if . >= 90 then "red" elif . >= 70 then "amber" else "gray" end) as $c |
        "\($c)|\(round)"
      end
  ),
  (.transcript_path // .transcriptPath // ""),
  (.conversation_id // .session_id // .conversationId // .sessionId // ""),
  (
    (.quotas // .quota // {})
    | to_entries[]
    | select((.value | type) == "object" and ((.value.disabled // false) | not) and (.value.remaining_fraction != null))
    | (.value.remaining_fraction * 100) as $pct
    | (if $pct <= 10 then "red" elif $pct < 30 then "amber" else "gray" end) as $c
    | "\($c)|\($pct | round)|\(fmt_rem(.value.reset_in_seconds))"
  )
' 2>/dev/null)

actual_cwd=""
vcs_branch=""
vcs_dirty=""
model_name=""
ctx_info=""
transcript_path=""
conv_id=""
quota_rows=""

line_idx=0
while IFS= read -r item; do
  line_idx=$((line_idx + 1))
  case "$line_idx" in
    1) actual_cwd="$item" ;;
    2) vcs_branch="$item" ;;
    3) vcs_dirty="$item" ;;
    4) model_name="$item" ;;
    5) ctx_info="$item" ;;
    6) transcript_path="$item" ;;
    7) conv_id="$item" ;;
    *)
      if [ -z "$quota_rows" ]; then
        quota_rows="$item"
      else
        quota_rows="${quota_rows}
${item}"
      fi
      ;;
  esac
done <<EOF
$parsed
EOF

# --- git / vcs branch + dirty flag ---
if [ -z "$vcs_branch" ]; then
  [ -z "$actual_cwd" ] && actual_cwd=$(pwd 2>/dev/null)
  if [ -n "$actual_cwd" ] && [ -d "$actual_cwd" ]; then
    vcs_branch=$(git -C "$actual_cwd" --no-optional-locks symbolic-ref --short HEAD 2>/dev/null)
    if [ -n "$vcs_branch" ]; then
      if ! git -C "$actual_cwd" --no-optional-locks diff --quiet --ignore-submodules=dirty 2>/dev/null \
        || ! git -C "$actual_cwd" --no-optional-locks diff --cached --quiet --ignore-submodules=dirty 2>/dev/null \
        || [ -n "$(git -C "$actual_cwd" --no-optional-locks ls-files --others --exclude-standard --directory --no-empty-directory 2>/dev/null | head -n 1)" ]; then
        vcs_dirty="1"
      fi
    fi
  fi
fi

# Colors — match hydro's palette (256-color)
green='\033[38;5;79m'
yellow='\033[38;5;221m'
gray='\033[38;5;109m'
amber='\033[38;5;215m'
red='\033[38;5;203m'
purple='\033[38;5;140m'
dim='\033[2m'
reset='\033[0m'

_color_code() {
  case "$1" in
    red) printf '%s' "$red" ;;
    amber) printf '%s' "$amber" ;;
    *) printf '%s' "$gray" ;;
  esac
}

# --- context window usage ---
ctx_part=""
if [ -n "$ctx_info" ]; then
  ctx_color=$(_color_code "${ctx_info%%|*}")
  ctx_pct="${ctx_info#*|}"
  [ -n "$ctx_pct" ] && ctx_part="${ctx_color}${ctx_pct}%${reset}"
fi

model_part=""
[ -n "$model_name" ] && model_part="${purple}${model_name}${reset}"

# --- last model output time (for 1h prompt cache window check) ---
_parse_last_output() {
  jq -Rrs '
    [ split("\n")[]
      | fromjson?
      | select(type == "object" and .type == "PLANNER_RESPONSE" and (.created_at | type) == "string")
      | .created_at
    ]
    | last // empty
    | sub("\\.[0-9]+"; "")
    | sub("\\+00:00$"; "Z")
    | fromdateiso8601?
    | select(. != null)
    | (now - .) as $age
    | (if (strflocaltime("%Y-%m-%d") == (now | strflocaltime("%Y-%m-%d"))) then
         strflocaltime("%H:%M")
       else
         strflocaltime("%m-%d %H:%M")
       end) as $label
    | "\($age | floor)|\($label)"
  ' 2>/dev/null
}

_resolve_transcript() {
  for cand in "$@"; do
    case "$cand" in
      *.jsonl) [ -f "$cand" ] && printf '%s' "$cand" && return 0 ;;
    esac
  done
  return 1
}

alt_transcript=""
case "$transcript_path" in
  *"/.gemini/antigravity/brain/"*)
    alt_transcript="${transcript_path%%/.gemini/antigravity/brain/*}/.gemini/antigravity-cli/brain/${transcript_path#*/.gemini/antigravity/brain/}"
    ;;
esac

cli_transcript=""
app_transcript=""
if [ -n "$conv_id" ]; then
  cli_transcript="$HOME/.gemini/antigravity-cli/brain/${conv_id}/.system_generated/logs/transcript.jsonl"
  app_transcript="$HOME/.gemini/antigravity/brain/${conv_id}/.system_generated/logs/transcript.jsonl"
fi

resolved_transcript=$(_resolve_transcript "$transcript_path" "$alt_transcript" "$cli_transcript" "$app_transcript")

last_out_part=""
if [ -n "$resolved_transcript" ]; then
  last_out_raw=$(tail -c 524288 "$resolved_transcript" 2>/dev/null | grep -F '"PLANNER_RESPONSE"' | tail -n 20 | _parse_last_output)
  if [ -z "$last_out_raw" ]; then
    last_out_raw=$(grep -F '"PLANNER_RESPONSE"' "$resolved_transcript" 2>/dev/null | tail -n 20 | _parse_last_output)
  fi
  if [ -n "$last_out_raw" ]; then
    last_out_age=${last_out_raw%%|*}
    last_out_label=${last_out_raw#*|}
    if [ -n "$last_out_label" ]; then
      last_out_color="$gray"
      if [ -n "$last_out_age" ] && [ "$last_out_age" -ge 3600 ] 2>/dev/null; then
        last_out_color="$red"
      elif [ -n "$last_out_age" ] && [ "$last_out_age" -ge 2700 ] 2>/dev/null; then
        last_out_color="$amber"
      fi
      last_out_part="${last_out_color}${last_out_label}${reset}"
    fi
  fi
fi

quota_parts=""
if [ -n "$quota_rows" ]; then
  while IFS= read -r row; do
    [ -z "$row" ] && continue
    q_color_name=${row%%|*}
    q_rest=${row#*|}
    rem=${q_rest%%|*}
    countdown=${q_rest#*|}
    [ -z "$rem" ] && continue
    color=$(_color_code "$q_color_name")
    if [ -n "$countdown" ]; then
      part="${color}${rem}%${reset}${dim} ${countdown}${reset}"
    else
      part="${color}${rem}%${reset}"
    fi
    if [ -z "$quota_parts" ]; then
      quota_parts="$part"
    else
      quota_parts="${quota_parts}${dim} · ${reset}${part}"
    fi
  done <<EOF
$quota_rows
EOF
fi

# --- assemble final line ---
# hydro layout: <branch[!]>  [<model> · <ctx used%> · <last output>]  [quota]
line=""
if [ -n "$vcs_branch" ]; then
  if [ -n "$vcs_dirty" ]; then
    line="${green}${vcs_branch}${yellow}!${reset}"
  else
    line="${green}${vcs_branch}${reset}"
  fi
fi

model_ctx="$model_part"
if [ -n "$ctx_part" ]; then
  if [ -n "$model_ctx" ]; then
    model_ctx="${model_ctx}${dim} · ${reset}${ctx_part}"
  else
    model_ctx="$ctx_part"
  fi
fi
if [ -n "$last_out_part" ]; then
  if [ -n "$model_ctx" ]; then
    model_ctx="${model_ctx}${dim} · ${reset}${last_out_part}"
  else
    model_ctx="$last_out_part"
  fi
fi

_append_bracket() {
  [ -z "$1" ] && return
  [ -n "$line" ] && line="${line}  "
  line="${line}${dim}[${reset}$1${dim}]${reset}"
}

_append_bracket "$model_ctx"
_append_bracket "$quota_parts"
printf "%b" "$line"
