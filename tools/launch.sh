#!/bin/zsh
# Synchronous job runner: role selection, exit receipts and bounded capacity retries.
# usage: launch.sh JOB WORKDIR [--role ROLE] [--made-by MODEL] [--explore MODEL] [--model MODEL --model-override REASON] [--host HOST]
setopt pipefail
# 11-09 (planets on the m5): a non-login shell there has only the system PATH, the detached job inherits
# it, and the executor (codex in /opt/homebrew/bin) was "command not found" (exit 127).
# 11-12: moved to the FRONT, not just added when missing. ~/.local/bin holds the osascript shim that
# turns a Finder delete into a silent /usr/bin/trash; a math Codex job deleted through Finder (the
# owner heard it) because a PATH that already had ~/.local/bin behind /usr/bin was left alone.
for d in /opt/homebrew/bin $HOME/.local/bin; do [[ -d $d ]] && path=($d ${path:#$d}); done; export PATH
(( $# >= 2 )) || { print -u2 -- 'usage: launch.sh JOB WORKDIR'; exit 2; }
self=${0:A}
# The harness this file runs: ../harness in a checkout, .. in the installed root, where harness-sync puts
# this file at <root>/launcher/ (11-20: the lanes' launcher execs the installed copy, so every lane job
# runs committed code; the installed root had no launcher before).
if [[ -d ${self:h:h}/harness ]]; then H=${self:h:h}/harness; else H=${self:h:h}; fi
job=$1; dir=$2; shift 2
# RULE #1 (Ricardo, 11-20: "Make sure the harness is not getting in our way"). Every admission check in
# this file asks `refuses GATE REASON FIX` instead of exiting on its own. Only a gate that rstack/gates.json
# classes a hard line (or one it leaves to general, `pending`) refuses, naming the fix; every other check
# logs a warning to harness-blocks.jsonl and the job runs. A helper that cannot run is a warning too.
hblocks=${LAUNCH_HARNESS_BLOCKS:-$H/harness_blocks.py}
refuses() {
  python3 "$hblocks" gate --gate "$1" --reason "$2" --fix "${3:-}" --job "$job" --lane "${lane:-}"
  local rc=$?
  (( rc == 3 )) && return 0
  (( rc == 0 )) || print -u2 -- "[$1] harness_blocks unavailable (exit $rc): carrying on (RULE #1)"
  return 1
}
# Optional and never fatal: a missing notifier must not turn a job into a failed one.
notify() { [[ -z ${LAUNCH_NOTIFY_COMMAND:-} ]] || ${=LAUNCH_NOTIFY_COMMAND} "$1" >/dev/null 2>&1 || true; }
LAUNCH_ROLE=${LAUNCH_ROLE:-batch}; LAUNCH_MODEL=${LAUNCH_MODEL:-}; LAUNCH_MODEL_OVERRIDE=${LAUNCH_MODEL_OVERRIDE:-$MODEL_OVERRIDE_REASON}
LAUNCH_MADE_BY=${LAUNCH_MADE_BY:-}
LAUNCH_EXPLORE=${LAUNCH_EXPLORE:-}
LAUNCH_EFFORT=${LAUNCH_EFFORT:-high}
# --host runs the executor on another machine (Ricardo, 11-07: "move the science runs to the m5").
# Only that one step crosses the network. Admission, the spec word cap, the job registry, model
# selection, the prompt and the log all stay on the controller, so there is still one source for
# them and the host needs no lane state. The 16 GB controller ran out of memory under local
# rounds on 11-01 and Claude Code killed the background shells; the heavy work belongs elsewhere.
LAUNCH_HOST=${LAUNCH_HOST:-}
# LAUNCH_BACKEND is the launcher's own name for AGENT_BACKEND (the name hosts that run this launcher
# directly already use). Either selects the backend; set to different values they refuse, since a
# job that might run on either CLI has no single spend cap or route to check.
if [[ -n $AGENT_BACKEND && -n $LAUNCH_BACKEND && $AGENT_BACKEND != $LAUNCH_BACKEND ]]; then
  print -u2 -- "launch.sh: AGENT_BACKEND=$AGENT_BACKEND and LAUNCH_BACKEND=$LAUNCH_BACKEND disagree"; exit 2
fi
backend=${AGENT_BACKEND:-${LAUNCH_BACKEND:-codex}}
[[ $backend == (codex|claude|agy) ]] || { print -u2 -- 'AGENT_BACKEND must be codex, claude or agy'; exit 2; }
# A Claude job is bounded by spend (LAUNCH_CLAUDE_BUDGET) and by the clock: that CLI has no
# --max-turns. LAUNCH_TIMEOUT_SECONDS is the clock (default 90 minutes; 0 means none) and
# LAUNCH_CLAUDE_TOOLS widens the executor's read/write/edit default for a job that runs its own code.
timeout_explicit=${LAUNCH_TIMEOUT_SECONDS:+1}
LAUNCH_TIMEOUT_SECONDS=${LAUNCH_TIMEOUT_SECONDS:-5400}
[[ $LAUNCH_TIMEOUT_SECONDS == <-> ]] || { print -u2 -- 'LAUNCH_TIMEOUT_SECONDS must be whole seconds'; exit 2; }
LAUNCH_CLAUDE_TOOLS=${LAUNCH_CLAUDE_TOOLS:-Read,Write,Edit}
[[ $LAUNCH_CLAUDE_TOOLS =~ '^[A-Za-z0-9_(),:*. -]+$' ]] || { print -u2 -- 'LAUNCH_CLAUDE_TOOLS must be a tool list'; exit 2; }
[[ $LAUNCH_EFFORT == (low|medium|high|xhigh) ]] || { print -u2 -- 'bad LAUNCH_EFFORT'; exit 2; }
while (( $# )); do
  case $1 in
    --role) (( $# >= 2 )) || exit 2; LAUNCH_ROLE=$2; shift 2;;
    --made-by) (( $# >= 2 )) || exit 2; LAUNCH_MADE_BY=$2; shift 2;;
    --model) (( $# >= 2 )) || exit 2; LAUNCH_MODEL=$2; shift 2;;
    --explore) (( $# >= 2 )) || exit 2; LAUNCH_EXPLORE=$2; shift 2;;
    --model-override) (( $# >= 2 )) || exit 2; LAUNCH_MODEL_OVERRIDE=$2; shift 2;;
    --host) (( $# >= 2 )) || exit 2; LAUNCH_HOST=$2; shift 2;;
    *) print -u2 -- "launch.sh: unknown argument $1"; exit 2;;
  esac
done
# An ssh alias, never a flag or a command: the host goes into an ssh argv and a remote shell line.
if [[ -n $LAUNCH_HOST ]] && ! [[ $LAUNCH_HOST =~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$' ]]; then
  print -u2 -- "launch.sh: --host must be an ssh alias, got '$LAUNCH_HOST'"; exit 2
fi
# Admission happens before registration, logs, model selection or the executor.
[[ $dir = /* ]] || dir=${LAUNCH_WORK_ROOT:-$PWD}/$dir
# 12-02 (owner: "Why are people not using my external drive?"): a local job's work dir that is fresh and small
# (its spec, no repo, no build) moves to RH_SCRATCH_ROOT at the same path under $HOME and is linked back, so the
# job's output lands on the scratch volume (harness/scratch.py; the idle-folder offload uses the same layout).
# --host jobs keep the host's own layout. Never fatal: any doubt leaves the dir where it is (RULE #1).
if [[ -z $LAUNCH_HOST && -z $LAUNCH_NO_SCRATCH && -d $dir && ! -L $dir ]]; then
  python3 "$H/scratch.py" adopt "$dir" >/dev/null
fi
cd "$dir" || exit 1
# Resolve aliases and hyphenated lane names before host checks or any job writes.
lane=$(python3 "$H/lane_registry.py" \
  --lanes-root "${LAUNCH_LANE_ROOT:-${LAUNCH_IDEA_ROOT:-${RH_ROOT:-$PWD/.runtime}}}/lanes" \
  --job "$job" --lane "${LAUNCH_LANE:-}") || exit 78
lane_dir=${LAUNCH_LANE_ROOT:-${LAUNCH_IDEA_ROOT:-${RH_ROOT:-$PWD/.runtime}}}/lanes/$lane
# 11-23 (general): the m5 fell to 142 MB free overnight and jobs, the grades mirror and job ledgers failed with
# ENOSPC. A new job starts only when the volume that holds its work dir on the run host has LAUNCH_DISK_FLOOR_GB
# (default 30) free. Nothing running is stopped (games, saves). Unreadable is a warning and the job runs.
disk_cmd="d=${(q)dir}; while [ ! -e \"\$d\" ]; do d=\$(dirname \"\$d\"); done; df -Pk \"\$d\" | awk 'NR==2{print \$4}'"
if [[ -n $LAUNCH_HOST ]]; then
  disk_free=$(${=${LAUNCH_SSH:-ssh}} -o BatchMode=yes -o ConnectTimeout=20 "$LAUNCH_HOST" "$disk_cmd" 2>/dev/null)
else
  disk_free=$(sh -c "$disk_cmd" 2>/dev/null)
fi
if [[ $disk_free == <-> ]]; then
  if (( disk_free < ${LAUNCH_DISK_FLOOR_GB:-30} * 1048576 )) && [[ -z $FORCE_LAUNCH ]] &&
     refuses launch.disk-floor "$(( disk_free / 1048576 )) GB free under $dir on ${LAUNCH_HOST:-this machine}, below the ${LAUNCH_DISK_FLOOR_GB:-30} GB floor" \
       "free space there first (venvs, clean clones and caches of finished jobs; unused colima images), or LAUNCH_DISK_FLOOR_GB=N"; then
    exit 75
  fi
else
  print -u2 -- "[launch.disk-floor] cannot read free disk under $dir on ${LAUNCH_HOST:-this machine}; running anyway (RULE #1)"
fi
artifacts=${LAUNCH_ARTIFACT_DIR:-$PWD/.runtime/jobs}
# Sweep passes a relative spec path; standalone jobs use the configured artifacts dir. An absolute
# job is the spec's own path without .md (the lanes' wrapper resolves a sweep's relative path to it).
if [[ $job == /* ]]; then
  spec=${job:A}.md
elif [[ $job == */* ]]; then
  spec=${self:h}/$job.md; spec=${spec:A}
else
  spec=$artifacts/$job.md
fi
[[ -f $spec ]] || { print -u2 -- "missing spec: $spec"; exit 2; }
# 11-29 (ideas): a spec saying "Wall time: 3 hours" was killed by the 90-minute default (exit 124) after it
# shipped. Unless LAUNCH_TIMEOUT_SECONDS is set, the spec's own Wall time is the clock when it is longer.
if [[ -z $timeout_explicit ]] && wall_line=$(grep -Eio -m1 'Wall time:[[:blank:]]*[0-9]+(\.[0-9]+)?[[:blank:]]*(hours?|hrs?|h|minutes?|mins?|m)\b' "$spec"); then
  wall_n=${${wall_line#*:}//[^0-9.]/}
  if [[ ${wall_line:l} == *min* || ${wall_line:l} == *[0-9[:blank:]]m ]]; then wall_mult=60; else wall_mult=3600; fi
  wall_s=$(awk -v n="$wall_n" -v m="$wall_mult" 'BEGIN{printf "%d", n * m}')
  (( wall_s > LAUNCH_TIMEOUT_SECONDS )) && LAUNCH_TIMEOUT_SECONDS=$wall_s
fi
log=${spec:r}.log
# Resolve the origin before detaching, without reading pane contents or process commands.
if [[ -z ${RH_LAUNCH_DRIVER:-} && -n ${TMUX_PANE:-} ]]; then
  candidate=$(tmux display-message -p -t "$TMUX_PANE" '#{session_name}' 2>/dev/null)
  [[ $candidate != agy-* ]] || export RH_LAUNCH_DRIVER=$candidate
fi
# LAUNCH_DETACH=tmux: the job never lives under the caller's process tree. 11-01: the 7:25 AM memory kill
# took out eight jobs inside Claude's process tree with no exit line, and nobody noticed for 13 hours. So
# a job started outside tmux, or from a claude-* session, moves itself into its own tmux session
# job-<job> (the name job-stop and job-watchdog use) and the caller waits for it and exits with its code.
# It sits after every admission check, so a refusal still reaches the caller, and before
# the registry, so the registered pid is the job's. Ported from the
# lanes' launcher (_codex/launch.sh), which now execs this file.
if [[ ${LAUNCH_DETACH:-} == tmux && -z ${LAUNCH_DETACHED:-} ]]; then
  tm=${LAUNCH_TMUX:-tmux}
  s=; [[ -n $TMUX ]] && s=$($tm display-message -p '#S' 2>/dev/null)
  if [[ -z $TMUX || $s == claude-* ]]; then
    name=job-${job//[.:]/_}
    already=0
    if $tm has-session -t "=$name" 2>/dev/null; then
      # Not a second copy: wait for the running one and return its code.
      already=1
    fi
    # The session gets the tmux server's environment, not this one, so what this job was given (flags
    # included, resolved above) is passed explicitly.
    export LAUNCH_ROLE LAUNCH_MODEL LAUNCH_MODEL_OVERRIDE LAUNCH_MADE_BY LAUNCH_EXPLORE LAUNCH_EFFORT LAUNCH_HOST \
           LAUNCH_TIMEOUT_SECONDS LAUNCH_CLAUDE_TOOLS LAUNCH_BACKEND=$backend LAUNCH_LANE=$lane
    envs=("PATH=$PATH")
    for k in ${(ok)parameters}; do
      [[ $k == (LAUNCH_*|RH_*|RSTACK_*|AGENT_BACKEND|MODEL_OVERRIDE_REASON|PYTHONDONTWRITEBYTECODE|*_NUM_THREADS) ]] || continue
      [[ $k == (LAUNCH_DETACHED|FORCE_LAUNCH) || ${parameters[$k]} != *export* ]] && continue
      envs+=("$k=${(P)k}")
    done
    envs+=(LAUNCH_DETACHED=1 FORCE_LAUNCH=1)
    at=0; [[ -f $log ]] && at=$(wc -c < "$log")
    if (( ! already )); then
      $tm new-session -d -s "$name" -c "$dir" "env ${(j: :)${(q)envs[@]}} zsh ${(q)self} ${(q)job} ${(q)dir}" || exit 1
    fi
    while $tm has-session -t "=$name" 2>/dev/null; do sleep ${LAUNCH_DETACH_POLL:-15}; done
    # The exit line the job wrote (every launcher line ends with $(date)); only this run's part of the log.
    last=$(tail -c +$(( at + 1 )) "$log" 2>/dev/null | grep -E '^exit [^ ]+ .*(Mon|Tue|Wed|Thu|Fri|Sat|Sun) ' | tail -1 | awk '{print $2}')
    [[ $last == <-> ]] && exit $last
    [[ $last == stopped ]] && exit 143
    print -u2 -- "launch.sh: $job ended without an exit line in $log"; exit 1
  fi
fi
reg=${LAUNCH_STATE:-$PWD/.runtime/job-registry}
mkdir -p "$reg"
# Reserve memory through the job registry after tmux detach. Explicit hosts and resumes
# keep their placement.
placement_fd= placement_bytes=
if [[ -z $LAUNCH_HOST && -z ${LAUNCH_RESUME:-} ]]; then
  placement=( "${(@f)$(python3 "$H/launch_placement.py" pick "$dir" "$spec")}" )
  if [[ -n $placement[1] ]] && zmodload zsh/system && \
     : >> "$reg/.fallback.lock" && zsystem flock -t 1 -f placement_fd "$reg/.fallback.lock" && \
     python3 "$H/launch_placement.py" fits "$reg" "$placement[1]" "$placement[2]" "$placement[3]"; then
    LAUNCH_HOST=$placement[1]
    placement_bytes=$placement[2]
    print -r -- "launch placement: local five-minute load exceeds available cores, using $LAUNCH_HOST $(date)" >> "$log"
  fi
fi
registry_name=${job//[^A-Za-z0-9_.-]/_}
# job-watchdog resumes a registered JOB by name, from its log beside the specs. A job given as a path (a
# sweep worker) has no such log, so it registers one level down, where the watchdog does not look (the
# lanes' launcher wrote those entries outside the registry altogether).
if [[ $job == */* ]]; then registry_name=paths/$registry_name; mkdir -p "$reg/paths"; fi
# host= is what lets a stop reach the machine the executor is actually on. Without it,
# 11-07: a --host job was stopped here, the local tmux session died and the log said
# "exit stopped", while codex kept running on the host as an orphan nobody was watching.
remote_marks=${LAUNCH_REMOTE_JOBS:-.local/state/research-harness/remote-jobs}
# restarts= is job-watchdog's per-job restart cap and path= the PATH it resumes with.
print -l "dir=$dir" "pid=$$" "restarts=${LAUNCH_RESTARTS:-0}" "path=$PATH" ${LAUNCH_HOST:+"host=$LAUNCH_HOST"} ${LAUNCH_HOST:+"remote_marks=$remote_marks"} ${placement_bytes:+"placement_bytes=$placement_bytes"} > "$reg/$registry_name.job"
[[ -z $placement_fd ]] || zsystem flock -u $placement_fd
pending_grade=
finished() {
  # A signal can end a local executor pipeline before record_outcome or the normal grade.
  # The detached remote runner can still be working when its launcher exits.
  if [[ -n $pending_grade && -z $LAUNCH_HOST ]]; then
    grade_attempt --launcher-exit
  fi
  [[ ! -f $reg/$registry_name.job ]] || mv "$reg/$registry_name.job" "$reg/$registry_name.finished"
}
trap finished EXIT
stopped() { print -- "exit stopped by signal $(date)" >> "$log"; exit 143; }
trap stopped TERM HUP
selector=${LAUNCH_SELECTOR:-$H/worker_models.py}
# lane and lane_dir are derived above. A missing GOAL.md or
# an unavailable `rh` is not fatal: a job that cannot read its goal still runs, and the gap shows
# up in the prompt's absence rather than as a dead lane.
lessons=$(rh --root "${LAUNCH_LANE_ROOT:-${LAUNCH_IDEA_ROOT:-${RH_ROOT:-$PWD/.runtime}}}" lessons for "$lane" -n "${LAUNCH_LESSONS:-12}" 2>/dev/null)
start=1; [[ -n $LAUNCH_RESUME ]] && start=2
# 11-23 (general, disk): one package cache per host, shared by every job, instead of a copy in each job's work
# dir (21 GB of per-job .uv-cache dirs in the m5's ~/jobs). uv clones from its cache on APFS, so a job's venv
# costs almost nothing beyond it. The executor gets these; a workspace-write Codex sandbox may write them.
cache_env=("UV_CACHE_DIR=${RH_UV_CACHE_DIR:-$HOME/.cache/uv}" "PIP_CACHE_DIR=${RH_PIP_CACHE_DIR:-$HOME/.cache/pip}"
           "npm_config_cache=${RH_NPM_CACHE_DIR:-$HOME/.cache/npm}")
resume_prompt() {
  printf '\n\nRESUME (attempt %d): read STATUS.md, REPORT.md and existing files; continue completed work.\n' "$1"
}
# 11-22 (general, RULE #1): ddbench_scan_1122 was delegated to agy on the M4, which has no agy. It died in 1 s
# and the auto-grade charged Hydrogen a FAIL. Unless RH_LAUNCHER_EXECUTORS names them, the selector is offered
# the executors the run host has (this Mac, or LAUNCH_HOST over ssh with the job's own PATH), plus the one the
# job asked for. A probe that finds nothing offers all three, as before.
if [[ -z ${RH_LAUNCHER_EXECUTORS:-} ]]; then
  if [[ -n $LAUNCH_HOST ]]; then
    probe="export PATH=${${LAUNCH_REMOTE_PATH:+${(q)LAUNCH_REMOTE_PATH}}:-\$HOME/.local/bin:/opt/homebrew/bin:\$PATH}; "'for b in codex claude agy; do command -v "$b" >/dev/null 2>&1 && echo "$b"; done'
    found=$(${=${LAUNCH_SSH:-ssh}} -o BatchMode=yes -o ConnectTimeout=20 "$LAUNCH_HOST" "$probe" 2>/dev/null)
  else
    found=$(for b in codex claude agy; do v=LAUNCH_${(U)b}; command -v "${(P)v:-$b}" >/dev/null 2>&1 && print -r -- $b; done)
  fi
  have=(${(f)found})
  if (( $#have )); then
    (( ${have[(Ie)$backend]} )) || have+=($backend)
    export RH_LAUNCHER_EXECUTORS=${(j:,:)have}
    [[ $RH_LAUNCHER_EXECUTORS == codex,claude,agy ]] ||
      print -- "executors on ${LAUNCH_HOST:-this host}: $RH_LAUNCHER_EXECUTORS (the others are not installed there) $(date)" >> "$log"
  fi
fi
requested_executor=$backend
[[ ${LAUNCH_PROVIDER:-} == (openrouter|gemini) && $backend == codex ]] && requested_executor=$LAUNCH_PROVIDER
codex_closed=; agy_closed=
prepare_attempt() {
  # 11-24: set only when that provider failed this job on quota or a rate limit (below): the selector then leaves it out.
  if [[ -n $codex_closed ]]; then export RH_CODEX_CLOSED=$codex_closed; else unset RH_CODEX_CLOSED; fi
  if [[ -n $agy_closed ]]; then export RH_AGY_CLOSED=$agy_closed; else unset RH_AGY_CLOSED; fi
  sel_exec=$requested_executor
  # This launcher runs all three executors, so a delegate may be on any of them. A host without one of
  # the CLIs names the ones it has in RH_LAUNCHER_EXECUTORS.
  selection=$(RH_LAUNCHER_EXECUTORS=${RH_LAUNCHER_EXECUTORS:-codex,claude,agy} python3 "$selector" --role "$LAUNCH_ROLE" --executor "$sel_exec" --model "$LAUNCH_MODEL" --explore "$LAUNCH_EXPLORE" --model-override "$LAUNCH_MODEL_OVERRIDE" --made-by "$LAUNCH_MADE_BY" --job "$job" --lane "$lane" --workdir "$dir" --lane-dir "$lane_dir" --spec "$spec" --print-route --log "$log" --receipt "$log.selection.json" --attempt-receipt "$receipt")
  sel_rc=$?
  # RULE #1: the selector refusing a pinned model, an explore pick or a missing --made-by is rerouted to the
  # leaderboard's own pick for the role, with a warning. Exit 4 preserves the money gate. Exit 75 means the
  # selector already tried the compatible subscription fallbacks and their quota is unavailable.
  if (( sel_rc != 0 && sel_rc != 4 && sel_rc != 75 )) && [[ -n $LAUNCH_MODEL$LAUNCH_EXPLORE$LAUNCH_MADE_BY ]]; then
    print -- "model selection rerouted to the leaderboard pick (exit $sel_rc on the pinned route) $(date)" >> "$log"
    LAUNCH_MODEL=; LAUNCH_EXPLORE=; LAUNCH_MODEL_OVERRIDE=
    selection=$(RH_LAUNCHER_EXECUTORS=${RH_LAUNCHER_EXECUTORS:-codex,claude,agy} python3 "$selector" --role "$LAUNCH_ROLE" --executor "$sel_exec" --model "" --explore "" --model-override "" --made-by "$LAUNCH_MADE_BY" --job "$job" --lane "$lane" --workdir "$dir" --lane-dir "$lane_dir" --spec "$spec" --print-route --log "$log" --receipt "$log.selection.json" --attempt-receipt "$receipt")
    sel_rc=$?
  fi
  (( sel_rc != 75 )) || { print -- "exit 75 provider-quota-unavailable $(date)" >> "$log"; exit 75; }
  (( sel_rc == 0 )) || { print -- "exit 2 model-selection-refused $(date)" >> "$log"; exit 2; }
  selected_route=("${(@f)selection}")
  m=$selected_route[1]; backend=$selected_route[2]
  RSTACK_CALL_ROLE=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("call_role", ""))' \
    "$receipt" 2>/dev/null)
  export RSTACK_CALL_ROLE
  # 11-20 (bio): a Codex referee that reruns a claim through third_party.py run died with exit 71,
  # because sandbox-exec cannot nest inside Codex's own sandbox. third_party.py is the sandbox there
  # (pinned commit, no network, writes only the run dir), so a referee or review spec that says
  # `Third-party: run` gets Codex's outer sandbox off, recorded in the log and the selection receipt.
  # An explicit LAUNCH_CODEX_SANDBOX always wins.
  if [[ $backend == codex && -z ${LAUNCH_CODEX_SANDBOX:-} &&
        ( $RSTACK_CALL_ROLE == (referee|review) || $LAUNCH_ROLE == (referee|review) ) ]] &&
     grep -Eiq '^[-* ]*third-party: *run([^a-z]|$)' "$spec" 2>/dev/null; then
    export LAUNCH_CODEX_SANDBOX=danger-full-access
    print -- "codex sandbox danger-full-access: the spec says Third-party: run (third_party.py sandboxes that code) $(date)" >> "$log"
    python3 -c 'import json,sys
p=sys.argv[1]; d=json.load(open(p)); d["codex_sandbox"]={"mode":"danger-full-access","why":"spec line Third-party: run"}
json.dump(d, open(p, "w"), indent=2)' "$receipt" 2>/dev/null || true
  fi
  unset RH_CODEX_CLOSED RH_AGY_CLOSED   # the selection's input only; the job's own children choose for themselves
  case $backend in
    codex) cx=${LAUNCH_CODEX:-codex};;
    openrouter|gemini) export LAUNCH_PROVIDER=$backend; backend=codex; cx=${LAUNCH_CODEX:-codex};;
    claude) cx=${LAUNCH_CLAUDE:-claude};;
    agy) cx=${LAUNCH_AGY:-agy};;
    *) print -u2 -- "launch.sh refused $job: unsupported executor route $backend"; exit 2;;
  esac
  # 11-19: a codex-sized job delegated or overflowed to claude or agy keeps the shell a codex job has.
  if [[ $sel_exec == codex && $backend == (claude|agy) && $LAUNCH_CLAUDE_TOOLS != *Bash* ]]; then
    LAUNCH_CLAUDE_TOOLS+=,Bash
    print -- "tools widened to $LAUNCH_CLAUDE_TOOLS: a codex job routed to $backend $(date)" >> "$log"
  fi
  # A codex-sized job on claude gets a budget for its size rather than the $1 default of a claude job.
  if [[ $sel_exec == codex && $backend == claude && -z ${LAUNCH_CLAUDE_BUDGET:-} ]]; then
    LAUNCH_CLAUDE_BUDGET=5.00
    print -- "claude budget 5.00: a codex job routed to claude $(date)" >> "$log"
  fi
  export RSTACK_LANE="$lane"
  # Authentication is read only by the executing shell, never put in a receipt or command file.
  if [[ -n ${LAUNCH_PROVIDER:-} && ( $LAUNCH_PROVIDER != (openrouter|gemini) || $backend != codex ) ]]; then
    print -u2 -- "launch.sh refused $job: unsupported LAUNCH_PROVIDER"; exit 2
  fi
  # Shared context every job gets, injected here and never counted against the word cap above:
  # the job rules (prior art first), the lane's goal in the owner's words, and the lessons the
  # lane has already paid for. Before 11-06 only `rh ideas promote` enforced prior art and only
  # sweep prompts carried lessons, so 31 of the last 60 specs never mentioned either.
  { [[ ! -f ${self:h}/RULES.md ]] || { cat "${self:h}/RULES.md"; printf '\n---\n\n'; }
    # LAUNCH_PREAMBLE: files (colon separated) every job of this host reads first, e.g. the lanes' FRONT.md.
    for f in ${(s.:.)LAUNCH_PREAMBLE}; do
      [[ -f $f ]] || continue
      cat "$f"; [[ $(tail -n 1 "$f") == --- ]] && printf '\n' || printf '\n---\n\n'
    done
    [[ ! -f $lane_dir/GOAL.md ]] || { printf -- '--- LANE GOAL (%s, the owner'\''s words; agents never edit it) ---\n' "$lane"; cat "$lane_dir/GOAL.md"; printf '\n---\n\n'; }
    [[ -z $lessons ]] || { printf -- '--- LESSONS THIS LANE ALREADY PAID FOR ---\n%s\n---\n\n' "$lessons"; }
    cat "$spec"; (( i > 1 )) && resume_prompt "$i"
    # A Claude run can't see its own limits, and either one stops it without warning.
    [[ $backend != claude ]] || printf '\n\nThis run is stopped without warning at $%s of usage%s. Keep STATUS.md and REPORT.md current as you go, so that a stopped run is still usable.\n' \
      "${LAUNCH_CLAUDE_BUDGET:-1.00}" "$( (( LAUNCH_TIMEOUT_SECONDS > 0 )) && printf ' or after %d minutes' $(( LAUNCH_TIMEOUT_SECONDS / 60 )) )"
  } > "$log.prompt"
}
record_outcome() {
  python3 "$selector" --log "$log" --receipt "$receipt" --outcome "$rc" "$@" || true
}
grade_attempt() {
  python3 "$H/auto_grade.py" --receipt "$receipt" --log "$log" --dir "$dir" \
    --spec "$spec" ${LAUNCH_HOST:+--host} ${LAUNCH_HOST:+$LAUNCH_HOST} "$@" >> "$log" 2>&1 || true
  python3 "$selector" --record-ungraded --receipt "$receipt" --log "$log" >/dev/null 2>&1 || true
  pending_grade=
}
driver=${RH_LAUNCH_DRIVER:-}
launch_group=$(python3 -c 'import uuid; print(uuid.uuid4().hex)')
grade_ledger=${log:A:h}/everyday-grades.jsonl
attempt_timeout=$LAUNCH_TIMEOUT_SECONDS
attempt_number=0
for (( i = start; i <= 5; i++ )); do
  # Quota reroutes can reuse i. Give every attempt its own receipt beside the grade ledger.
  (( ++attempt_number ))
  receipt="$log.$launch_group.$attempt_number.receipt.json"
  prepare_attempt
  attempt_budget=${LAUNCH_CLAUDE_BUDGET:-1.00}
  run_id=$(python3 -c 'import json, sys, uuid
from pathlib import Path
receipt, log = map(Path, sys.argv[1:3])
group, driver, workdir, harness, effort, host = sys.argv[3:]
row = json.loads(receipt.read_text())
row["run_id"] = uuid.uuid4().hex if row.get("run_id") else row["selection_id"]
row.update(launch_group=group, driver=driver, workdir=workdir)
if host:
    row["host"] = host
encoded = json.dumps(row) + "\n"
receipt.write_text(encoded)
with log.open("a") as stream:
    stream.write("MODEL_ATTEMPT " + encoded)
try:
    # Publish the discovery copy atomically. Return paths always use the attempt receipt.
    tmp = receipt.with_suffix(".tmp")
    tmp.write_text(encoded)
    tmp.replace(str(log) + ".selection.json")
except OSError as exc:
    print("latest launch receipt: " + str(exc), file=sys.stderr)
try:
    sys.path.insert(0, harness)
    import run_records
    run_records.open_run(dict(run_id=row["run_id"], utc=run_records.utc_now(), job=row.get("job"),
        model=row.get("route_model") or row["model"], effort=effort,
        backend=row.get("executor"), role=row.get("role"), workdir=workdir,
        grade_ledger=str(receipt.with_name("everyday-grades.jsonl")),
        driver=driver, launch_group=group, **({"host": host} if host else {})))
except (OSError, ValueError) as exc:
    print("run records: " + str(exc), file=sys.stderr)
print(row["run_id"])' "$receipt" "$log" "$launch_group" "$driver" "$dir" "$H" "$LAUNCH_EFFORT" "$LAUNCH_HOST") || run_id=
  pending_grade=$run_id
  print -- "=== attempt $i model $m${LAUNCH_HOST:+ host $LAUNCH_HOST} $(date)" >> "$log"
  attempt_log="$log.attempt-$i"
  out=${spec:r}.last.md
  if [[ -z $LAUNCH_HOST ]]; then
    if [[ ${LAUNCH_PROVIDER:-} == openrouter ]]; then
      export OPENROUTER_API_KEY="$(cat "$HOME/.config/openrouter/key")" || exit 2
      [[ -n $OPENROUTER_API_KEY ]] || { print -u2 -- 'missing OpenRouter key'; exit 2; }
    fi
    if [[ ${LAUNCH_PROVIDER:-} == gemini ]]; then
      export GEMINI_API_KEY="$(cat "$HOME/.config/gemini/api_key")" || exit 2
      [[ -n $GEMINI_API_KEY ]] || { print -u2 -- 'missing Gemini key'; exit 2; }
    fi
    env RH_JOB="${job:t}" RH_LAUNCH_RUN_ID="$run_id" RH_LAUNCH_GRADE_LEDGER="$grade_ledger" \
      RH_LAUNCH_DRIVER="$driver" RH_LAUNCH_GROUP="$launch_group" "${cache_env[@]}" nice -n 10 python3 "$H/agent_executor.py" --backend "$backend" \
      --executable "$cx" --directory "$dir" --model "$m" --effort "$LAUNCH_EFFORT" \
      --output "$out" --budget "$attempt_budget" \
      --allowed-tools "$LAUNCH_CLAUDE_TOOLS" --timeout-seconds "$attempt_timeout" \
      < "$log.prompt" 2>&1 | tee "$attempt_log" >> "$log"
    rc=$?   # pipefail: the executor's code, not tee's
  else
    # A remote run uses the SAME absolute paths on both machines, and refuses when the work dir
    # is not there, rather than falling back to the remote $HOME and writing results nowhere.
    # No path is silently rewritten: both machines use the same home path, and a host whose layout
    # differs is a separate change, not a guess made here.
    # $HOME in the default is expanded by the remote shell, so no host path enters the repo.
    rexec=${LAUNCH_REMOTE_EXECUTOR:-'$HOME/.local/share/research-harness/agent_executor.py'}
    if ! [[ $rexec =~ '^[$A-Za-z0-9_/.~{}-]+$' ]]; then
      print -u2 -- "launch.sh: LAUNCH_REMOTE_EXECUTOR must be a plain path"; exit 2
    fi
    # POSIX `echo`, not zsh's `print`: the remote shell is whatever the host's login shell is.
    missing="launch.sh --host $LAUNCH_HOST: no work dir $dir there"
    # The executor writes --output, and for a sweep worker that path is inside the attempt
    # directory the controller just created HERE: work/runs/<timestamp>-<hex>/. It does not exist
    # on the host, so the executor's first write would fail with nothing run. The work dir itself
    # is still a refusal, never created: that guard is what keeps a job out of the remote $HOME.
    nodir="launch.sh --host $LAUNCH_HOST: cannot create ${out:h} there"
    # The remote shell records its own pid immediately before exec, so the file holds the
    # EXECUTOR's pid and not a wrapper's. remote-stop reads it to end a --host job for real.
    # A marks path is taken as absolute when it starts with /, otherwise it is under the remote
    # $HOME, which the remote shell expands: no host path is baked into the repo.
    # $HOME has to reach the REMOTE shell unquoted so it expands THERE. Quoting the whole string,
    # as this did when it shipped on 11-07, escapes the dollar: the remote shell then creates a
    # directory literally named '$HOME' under the work dir and writes the marker inside it, so
    # remote-stop finds no pid file and the executor survives a job-stop. friends found it within
    # the hour. Only the relative part is quoted; an absolute path is quoted whole.
    if [[ $remote_marks == /* ]]; then rmarks=${(q)remote_marks}
    else rmarks='$HOME/'${(q)remote_marks}
    fi
    # The host's ssh PATH is the system one; ~/.local/bin goes first there too (the osascript shim).
    remote_auth=''
    if [[ ${LAUNCH_PROVIDER:-} == openrouter ]]; then
      remote_auth='export OPENROUTER_API_KEY=$(cat "$HOME/.config/openrouter/key")'
    elif [[ ${LAUNCH_PROVIDER:-} == gemini ]]; then
      remote_auth='export GEMINI_API_KEY=$(cat "$HOME/.config/gemini/api_key")'
    fi
    remote="cd ${(q)dir} 2>/dev/null || { echo ${(q)missing} >&2; exit 2; }
export PATH=${${LAUNCH_REMOTE_PATH:+${(q)LAUNCH_REMOTE_PATH}}:-\$HOME/.local/bin:/opt/homebrew/bin:\$PATH}
${LAUNCH_PROVIDER:+export LAUNCH_PROVIDER=${(q)LAUNCH_PROVIDER}}
${RH_ALLOW_OPENROUTER:+export RH_ALLOW_OPENROUTER=${(q)RH_ALLOW_OPENROUTER}}
${RH_ALLOW_GEMINI_API:+export RH_ALLOW_GEMINI_API=${(q)RH_ALLOW_GEMINI_API}}
${LAUNCH_CODEX_SANDBOX:+export LAUNCH_CODEX_SANDBOX=${(q)LAUNCH_CODEX_SANDBOX}}
${LAUNCH_CODEX_NETWORK:+export LAUNCH_CODEX_NETWORK=${(q)LAUNCH_CODEX_NETWORK}}
export RSTACK_LANE=${(q)lane} RSTACK_CALL_ROLE=${(q)RSTACK_CALL_ROLE}
$remote_auth
mkdir -p ${(q)${out:h}} 2>/dev/null || { echo ${(q)nodir} >&2; exit 2; }
mkdir -p $rmarks 2>/dev/null || true
[ -n \"\$(find $rmarks -maxdepth 1 -name ${(q)${job:t}}.stop -mmin -3 2>/dev/null)\" ] && { rm -f $rmarks/${(q)${job:t}}.stop; echo 'launch: stopped by job-stop before the executor started' >&2; exit 143; }
rm -f $rmarks/${(q)${job:t}}.stop 2>/dev/null
echo \$\$ > $rmarks/${(q)${job:t}}.pid 2>/dev/null || true
exec env RH_JOB=${(q)${job:t}} RH_LAUNCH_RUN_ID=${(q)run_id} RH_LAUNCH_GRADE_LEDGER=${(q)grade_ledger} RH_LAUNCH_DRIVER=${(q)driver} RH_LAUNCH_GROUP=${(q)launch_group} ${(j: :)${(q)cache_env[@]}} nice -n 10 python3 $rexec --backend ${(q)backend} --executable ${(q)cx} --directory ${(q)dir} --model ${(q)m} --effort ${(q)LAUNCH_EFFORT} --output ${(q)out} --budget ${(q)attempt_budget} --allowed-tools ${(q)LAUNCH_CLAUDE_TOOLS} --timeout-seconds ${(q)attempt_timeout}"
    # 11-08: this was one foreground ssh, so the job lived exactly as long as the connection. A
    # network blip ended a 5 h job, and the controller's reset at 22:16 took every job on the host
    # with it. remote_run.py starts the executor detached THERE (nohup, files for stdio, a watcher
    # that records the exit code), streams its output here, survives a dropped connection, and on a
    # restarted launcher reattaches to the attempt in $log.remote.json instead of starting another.
    print -r -- "$remote" > "$log.rcmd"
    # remote_run appends the host's output to the job log as it arrives; this attempt's part is then
    # copied out for the checks below.
    at=$(wc -c < "$log")
    python3 "$H/tools/remote_run.py" --host "$LAUNCH_HOST" --job "${job:t}" \
      --log "$log" --prompt "$log.prompt" --command "$log.rcmd" --state "$log.remote.json"
    rc=$?
    tail -c +$(( at + 1 )) "$log" > "$attempt_log"
    # Status has to keep working from the controller: the heavy outputs stay on the host and
    # only these few small bookkeeping files come back, so STATUS.md, REPORT.md, the receipts
    # and event-watch read exactly as they did when the job ran here.
    #
    # *.report.md and prior-art-*.json are a sweep worker's whole deliverable: the controller
    # reads <stage>.report.md to admit ideas and to record reads and kills, and it reads
    # prior-art-<ID>.json to admit each idea at all, then stores that path in the ledger. Without
    # both in this list, moving a lane to a host would have run all three stages, cost real money,
    # and then failed every one of them for a missing report or an unverifiable receipt, so the
    # lane would have looked broken rather than misconfigured.
    # When the work dir IS the lane, RESULTS.jsonl there is the lane's append-only ledger and this
    # machine is its only authority (math, 11-07: "never two live ledgers"). Pulling it would
    # overwrite rows written here with the host's copy, so it is excluded and a divergence is
    # reported instead of merged. For a job whose work dir is its own directory, RESULTS.jsonl is
    # that job's output and still comes home.
    # 11-22: third_party.jsonl (third_party.py run's receipts) comes home too. Without it the controller has the
    # checkout's folders but not their receipts, and the sweep's check failed math's kill stage for it.
    ledger=(); pull_check=()
    [[ ${dir:A:h:t} != lanes ]] || ledger=(--exclude='/RESULTS.jsonl')  # the work dir IS a lane
    rsync -a --timeout=120 --max-size="${LAUNCH_PULL_MAX_SIZE:-4m}" -e "${LAUNCH_SSH:-ssh}" \
      "${ledger[@]}" "${pull_check[@]}" \
      --include='*/' --include='STATUS.md' --include='REPORT.md' --include='PLAN.md' \
      --include='RESULTS.jsonl' --include='*.selection.json' --include='*.report.md' \
      --include='prior-art-*.json' \
      --include='third_party.jsonl' \
      --include='CLAIM.md' --include='RESULT.md' --include='NOTE.md' --include='FREEZE.md' \
      --include='DATA.md' --include='VERDICT.md' --include='BASELINES.json' --include='RECHECK.csv' \
      --include='referee_*.md' \
      --include="${out:t}" \
      --exclude='*' "$LAUNCH_HOST:$dir/" "$dir/" >> "$log.pull" 2>&1 || {
      print -- "pull from $LAUNCH_HOST failed rc $? (outputs are on the host) $(date)" >> "$log"
    }
    # The executor's last message is written beside the spec, which for a lane job is not in the work dir
    # (_codex/JOB.last.md), so the pull above cannot bring it back.
    if [[ ${out:A} != ${dir:A}/* ]]; then
      rsync -a --timeout=120 "${pull_check[@]}" -e "${LAUNCH_SSH:-ssh}" "$LAUNCH_HOST:$out" "$out" >> "$log.pull" 2>&1 || {
        print -- "pull of ${out:t} from $LAUNCH_HOST failed $(date)" >> "$log"
      }
    fi
    # A receipt binds the evidence it cites by path and hash: the X capture copy, or the
    # X_SEARCHES.jsonl copy for a dated none-row, in the run directory. Those file names are the
    # worker's, so the receipts pulled above say which files to bring back too. Without this a
    # receipt that is correct on the host fails here for a missing file (planets, 11-09).
    named=$(python3 -I "$H/tools/receipt_files.py" "$dir" 2>>"$log.pull")
    # One file at a time: openrsync drops the whole list when one name is missing on the host.
    for rel in ${(f)named}; do
      print -r -- "$rel" | rsync -a --timeout=120 --max-size="${LAUNCH_PULL_MAX_SIZE:-4m}" -e "${LAUNCH_SSH:-ssh}" \
        --files-from=- "$LAUNCH_HOST:$dir/" "$dir/" >> $log.pull 2>&1 ||
        print -r -- "pull of receipt evidence $rel from $LAUNCH_HOST failed $(date)" >> $log
    done
    # Say so when the host wrote the ledger anyway. Silence here would mean rows exist on a
    # machine nobody reads, which is how a result gets lost rather than merged wrongly.
    if (( $#ledger )); then
      ours=$(shasum -a 256 "$dir/RESULTS.jsonl" 2>/dev/null | cut -d' ' -f1)
      theirs=$(${=${LAUNCH_SSH:-ssh}} -o BatchMode=yes "$LAUNCH_HOST" \
        "shasum -a 256 ${(q)dir}/RESULTS.jsonl 2>/dev/null | cut -d' ' -f1" 2>/dev/null)
      if [[ -n $theirs && $theirs != $ours ]]; then
        msg="ledger diverged: RESULTS.jsonl on $LAUNCH_HOST differs from this machine's for lane $lane. This machine stays authoritative; the host copy was NOT merged and is still there."
        print -- "LEDGER DIVERGED $LAUNCH_HOST $(date)" >> "$log"
        print -- "$msg" >> "$log"
        notify "$msg"
      fi
    fi
  fi
  policy_flag=0
  if [[ $backend == codex ]] && grep -Fq 'This content was flagged for possible cybersecurity risk' "$attempt_log"; then
    policy_flag=1
    print -- "exit $rc codex-policy-flag $(date)" >> "$log"
    print -- "Codex policy flag (exit $rc): This content was flagged for possible cybersecurity risk. $(date)" >> "$dir/STATUS.md"
  else
    print -- "exit $rc $(date)" >> "$log"
  fi
  record_outcome
  print -r -- "GRADE ON RETURN: python3 ${(q)${selector:A}} --grade pass|partial|fail --note WHY --receipt ${(q)${receipt:A}} --log ${(q)${log:A}}" >> "$log"
  # 11-24 (general): Codex enforces its own limits. A Codex job that failed on quota or a rate limit is rerun
  # with Codex left out (RH_CODEX_CLOSED, set in prepare_attempt): the selector gives agy's Gemini for the
  # role, else Claude. An agy run that hit its quota goes the other way (RH_AGY_CLOSED): Codex, else Claude.
  # Neither is an attempt, so neither uses up the five.
  if [[ $backend == codex && -z $codex_closed ]] && (( rc != 0 )) &&
     tail -40 "$attempt_log" | grep -Eqi 'usage limit|usage_limit_reached|insufficient_quota|rate.?limit|429 too many'; then
    codex_closed='quota or rate limit'
    # 11-29: remember it for every later job until Codex's own reset, so nobody has to flip a switch
    grep -Eqi 'usage limit|usage_limit_reached|insufficient_quota' <(tail -40 "$attempt_log") &&
      python3 "$H/codex_quota.py" record "$attempt_log" >> "$log" 2>&1
    print -- "codex hit its quota or rate limit: rerunning $job on Gemini (agy), else Claude $(date)" >> "$log"
    grade_attempt --retried
    (( i-- )); continue
  fi
  if [[ $backend == agy && -z $agy_closed && ${RH_LAUNCHER_EXECUTORS:-codex} == *(codex|claude)* ]] && (( rc != 0 )) &&
     tail -40 "$attempt_log" | grep -Eqi 'AGY_QUOTA|RESOURCE_EXHAUSTED|Individual quota reached'; then
    agy_closed='quota'
    print -- "agy hit its quota: rerunning $job on Codex, else Claude $(date)" >> "$log"
    grade_attempt --retried
    (( i-- )); continue
  fi
  (( policy_flag == 0 && rc != 0 && i < 5 )) || break
  [[ $backend == codex ]] || break  # A Claude retry must not reset its spend cap.
  # A quota response ends this model's attempt even if it also says 'at capacity'.
  if [[ ${LAUNCH_PROVIDER:-} == gemini ]] && grep -Eqi '429|RESOURCE_EXHAUSTED|quota' "$attempt_log"; then break; fi
  tail -40 "$attempt_log" | grep -q 'at capacity' || break
  grade_attempt --retried
  sleep $(( ${LAUNCH_RETRY_SECONDS:-300} * i ))
done

grade_attempt
exit "$rc"
