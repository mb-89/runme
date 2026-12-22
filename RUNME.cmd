:<<"::SH"
@echo off
setlocal
rem RUNME, for cmd, PowerShell and sh in one file. Its documentation is below the line ::SH, where the sh part starts.
rem This part runs on Windows only: it finds the bash of Git for Windows, installs Git when it is missing, and gives
rem that bash this same file. No labels here: cmd can miss a label in a file with LF line ends.
set "bash="
for %%i in (1 2) do if not defined bash (
  for %%r in ("%ProgramW6432%\Git" "%ProgramFiles%\Git" "%LocalAppData%\Programs\Git") do if exist "%%~r\bin\bash.exe" set "bash=%%~r\bin\bash.exe"
  if not defined bash for %%g in (git.exe) do if not "%%~$PATH:g"=="" for %%r in ("%%~dp$PATH:g.." "%%~dp$PATH:g..\..") do if exist "%%~fr\bin\bash.exe" set "bash=%%~fr\bin\bash.exe"
  if %%i==1 if not defined bash (
    >&2 echo RUNME: installing Git: winget install --id Git.Git -e --source winget
    >&2 winget install --id Git.Git -e --source winget --accept-package-agreements --accept-source-agreements <nul
  )
)
if not defined bash (
  >&2 echo RUNME: refused: Git for Windows is missing and winget did not bring it; remedy: install Git, then run RUNME again
  exit /b 2
)
rem The words go over in a variable: the bash would expand a * and change quotes. The last line is one line, since an
rem update may replace this file while it runs.
set "me=%~f0"
set RUNME_LINE=%*
"%bash%" "%me:\=/%" & exit /b
::SH
# RUNME starts the tool in this folder: it installs the programs that are missing, prepares the tool, and runs it with
# every word you typed, in your folder. RUNME is the same file in every project. The project says what to do in the
# section runme: of the se.yaml beside it:
#   runme:
#     need: git uv                 programs the tool needs; RUNME installs a missing one
#     get-NAME: sh tools/get.sh    how to install NAME, where the package manager has no package of that name
#     prepare: node build.js       runs before each start, in this folder, so it must be quick when nothing changed
#     run: node $here/tool.js      the tool: one program with its first words; $here is this folder, without quotes
#     check: off                   no look for a newer version
# Only run: is required. The lines are shell commands. RUNME reads one line per key, with two spaces before the key and
# plain text after it, and refuses all other YAML there. Put a longer command in a script.
# RUNME's own words follow --runme: setup (install and prepare, do not run the tool), update (take the new version of
# the tool) and update-runme (take the new version of this file, for the tool's maintainer).
# RUNME looks for new versions at most once a day, in the background, and tells you at the next start. It never does so
# in CI, without a terminal, or with RUNME_NO_CHECK=1. It changes nothing by itself.
set -eu
version=1
source=https://github.com/mb-89/runme
die() { echo "RUNME: refused: $1; remedy: $2" >&2; exit 2; }
has() { command -v "$1" >/dev/null 2>&1; }
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
PATH="$PATH:${HOME-}/.local/bin" # uv's own installer puts uv there
pm=
case $(uname -s) in
  MINGW* | MSYS*)
    pm=winget here=$(cygpath -m "$here")
    # The words of the batch part, split as Windows programs split them.
    [ -z "${RUNME_LINE-}" ] || eval "set -- $(awk 'BEGIN { s = ENVIRON["RUNME_LINE"]; q = "\047"
      for (i = 1; i <= length(s); i++) { c = substr(s, i, 1)
        if (c == "\\") { b++; a = a c; on = 1; continue }
        if (c == "\"") { a = substr(a, 1, length(a) - int((b + 1) / 2)); on = 1
          if (b % 2) a = a c; else if (open && substr(s, i + 1, 1) == c) { a = a c; i++ } else open = !open }
        else if (open || c != " " && c != "\t") { a = a c; on = 1 }
        else if (on) { gsub(q, q "\"" q "\"" q, a); printf "%s ", q a q; a = ""; on = 0 }
        b = 0 }
      if (on) { gsub(q, q "\"" q "\"" q, a); print q a q } }')"
    unset RUNME_LINE
    export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*' ;; # or a word such as /x becomes a path
  *) for p in brew dnf apt-get; do ! has $p || pm=$p; done ;;
esac

news=${XDG_CACHE_HOME:-${HOME-}/.cache}/runme/$(printf %s "$here" | cksum | tr ' ' -) # what the last look found
ask() { # git, which never asks for a password
  GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=never GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh} -oBatchMode=yes" git "$@" </dev/null
}
newest() { ask ls-remote "$source" 'refs/tags/v*' | sed -n 's,.*refs/tags/v\([0-9][0-9]*\)$,\1,p' | sort -n | tail -n 1; }
look() { # what is new: the branch this clone follows, and RUNME itself
  if [ -e "$here/.git" ] && cd "$here" && branch=$(git symbolic-ref -q --short HEAD) &&
    remote=$(git config "branch.$branch.remote") && merge=$(git config "branch.$branch.merge"); then
    new=$(ask ls-remote "$remote" "$merge" | cut -f 1)
    [ -z "$new" ] || git merge-base --is-ancestor "$new" HEAD ||
      echo "RUNME: there is a newer version of this tool; to take it: \"$here/RUNME.cmd\" --runme update"
  fi
  new=$(newest)
  [ "${new:-0}" -le $version ] ||
    echo "RUNME: version $new of RUNME is out, this is $version; to take it: \"$here/RUNME.cmd\" --runme update-runme"
}

word=
[ "${1-}" != --runme ] || word=${2:-none}
case $word in
  "" | setup) ;;
  update)
    cd "$here"
    [ -e .git ] || die "this copy is no git clone" "download the new version and replace this folder"
    [ -z "$(git status --porcelain -uno)" ] || die "this clone has changes of your own" "commit them or put them away (git stash)"
    old=$(git rev-parse HEAD)
    git pull -q --ff-only || die "git could not take the new version; the old one is as it was" "read git's message above"
    sh RUNME.cmd --runme setup || { git reset -q --keep "$old"
      die "the new version did not get ready; this clone is back at the old one" "read the message above, or try again later"; }
    rm -f "$news"
    echo "RUNME: this tool is at $(git log -1 --format='%h, %cs')" >&2
    exit ;;
  update-runme)
    new=$(newest) && [ -n "$new" ] || die "no answer from $source" "try again later"
    [ "$new" -gt $version ] || { echo "RUNME: version $version is the newest" >&2; exit; }
    tmp=$here/.runme-new
    trap 'rm -rf "$tmp"' EXIT
    rm -rf "$tmp"
    ask -c advice.detachedHead=false clone -q --depth 1 --branch "v$new" "$source" "$tmp" &&
      grep -qx "version=$new" "$tmp/RUNME.cmd" && sh -n "$tmp/RUNME.cmd" && chmod +x "$tmp/RUNME.cmd" &&
      mv -f "$tmp/RUNME.cmd" "$here/RUNME.cmd" ||
      die "version $new of RUNME did not arrive whole; the old one is as it was" "try again later"
    rm -f "$news"
    echo "RUNME: version $version is now $new; read the change (git diff), then commit it" >&2
    exit ;;
  *) die "RUNME $version has no word \"$word\"" "use --runme setup, update or update-runme; without --runme every word goes to the tool" ;;
esac

[ -f "$here/se.yaml" ] || die "there is no se.yaml beside RUNME, in $here" "write one with a section runme: and in it a line run: (see the head of RUNME.cmd)"
section=$(LC_ALL=C awk '
  function no(why, remedy) { bad = "se.yaml, line " NR ": " why "; remedy: " remedy; exit }
  { sub(/\r$/, "") }
  /^[ \t]*(#|$)/ { next }
  /^[^ \t]/ { on = 0 }
  /^["\047]?runme["\047]?[ \t]*:/ {
    if ($0 !~ /^runme:[ \t]*$/ && $0 !~ /^runme:[ \t]+#/) no("RUNME cannot read this section", "write only runme: on this line, and each key on its own line below it")
    if (found++) no("this is a second section runme:", "keep one")
    on = 1; next }
  !on { next }
  !/^  [^ \t:]+: +[^ ]/ { no("this is no line of the form \"  key: text\"", "write two spaces, the key, a colon, a space and the text, all on one line") }
  { key = $1; sub(/:$/, "", key); text = $0; sub(/^[^:]*: +/, "", text); sub(/ +$/, "", text) }
  key !~ /^(need|prepare|run|check|get-[A-Za-z0-9._+-]+)$/ { no("RUNME does not know the key " key, "use need, get-NAME, prepare, run or check") }
  key in seen { no("the key " key " is there twice", "keep one") }
  text !~ /^[A-Za-z0-9_.\/$]/ || text ~ /\t|: | #|:$/ { no("RUNME reads only plain text: no quotes at the start, no list, no block, no \": \" and no comment after the text", "write it plainly, or put the command in a script and name the script here") }
  key == "need" && text ~ /[^A-Za-z0-9._+ -]/ { no("need: takes only names of programs", "write them with a space between, such as need: git node") }
  key == "check" && text != "off" { no("check: takes only off", "write check: off, or remove the line") }
  { seen[key]; out = out key "=" text "\n" }
  END {
    if (!bad && !found) bad = "se.yaml has no section runme:; remedy: add the line runme: and below it a line \"  run: \" with the command of the tool"
    if (!bad && !("run" in seen)) bad = "the section runme: of se.yaml has no line run:; remedy: add a line \"  run: \" with the command of the tool"
    if (bad) { print bad; exit 2 }
    printf "%s", out }' "$here/se.yaml") || { echo "RUNME: refused: $section" >&2; exit 2; }
value() { printf '%s\n' "$section" | sed -n "s/^$1=//p"; }

recipe() { # <program>: the command that installs it here, or nothing
  p=$1
  case $pm:$1 in
    winget:git) p=Git.Git ;; winget:go) p=GoLang.Go ;; winget:uv) p=astral-sh.uv ;;
    winget:node | winget:npm) p=OpenJS.NodeJS.LTS ;;
    apt-get:go) p=golang-go ;; dnf:go) p=golang ;; apt-get:node | dnf:node) p=nodejs ;; brew:npm) p=node ;;
    brew:uv) ;; *:uv) echo "curl -LsSf https://astral.sh/uv/install.sh | sh"; return ;;
    winget:*) return ;;
  esac
  sudo=
  [ "$(id -u)" = 0 ] || if [ -t 0 ]; then sudo="sudo "; else sudo="sudo -n "; fi
  case $pm in
    winget) echo "winget install --id $p -e --source winget --accept-package-agreements --accept-source-agreements" ;;
    brew) echo "brew install $p" ;;
    dnf) echo "${sudo}dnf install -y -q $p" ;;
    apt-get) p="${sudo}env DEBIAN_FRONTEND=noninteractive apt-get install -y -q $p" # a fresh machine has no package list
      echo "$p || { ${sudo}apt-get update -q && $p; }" ;;
  esac
}
get() { # <program>: installs it
  how=$(value "get-$1")
  how=${how:-$(recipe "$1")}
  [ -n "$how" ] || die "$1 is missing and RUNME knows no way to install it here" "install $1, then run RUNME again"
  case $how in curl*) has curl || (get curl) || exit ;; esac
  echo "RUNME: installing $1: $how" >&2
  (cd "$here" && sh -c "$how") </dev/null >&2 || :
  [ "$pm" != winget ] || # an installer changes the PATH of the next terminal only
    PATH="$PATH:$(cygpath -p "$(powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','Machine')+';'+[Environment]::GetEnvironmentVariable('Path','User')" </dev/null | tr -d '\r')")"
  has "$1" || die "$1 is still missing" "install $1, then run RUNME again"
}
for p in $(value need); do has "$p" || get "$p"; done
prepare=$(value prepare)
[ -z "$prepare" ] || (cd "$here" && sh -c "$prepare") </dev/null >&2 ||
  die "the prepare line of se.yaml failed: $prepare" "read the message above"
[ -z "$word" ] || exit 0

if [ -t 2 ] && [ -z "${CI-}${RUNME_NO_CHECK-}$(value check)" ] && has git; then
  today=$(date +%Y-%m-%d)
  if [ -s "$news" ]; then cat "$news" >&2; rm -f "$news"; fi
  if [ "$(cat "$news.day" 2>/dev/null)" != "$today" ] && (mkdir -p "${news%/*}" && echo "$today" >"$news.day") 2>/dev/null; then
    # Of nobody and deaf to HUP: the tool does not get it as a child, and it lives on when the terminal closes.
    (trap '' HUP; (look >"$news.new" && mv -f "$news.new" "$news") </dev/null >/dev/null 2>&1 &)
  fi
fi
run=$(value run)
set -f # with IFS empty, $here stays one word without quotes
IFS=
eval "exec $run \"\$@\""
