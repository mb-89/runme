# Design

**What it is.** RUNME installs what is missing, prepares the tool, and becomes the tool. It is no version manager, no
task runner and no installer of SE. A test holds it at 200 lines.

**One file, `RUNME.cmd`.** cmd runs only a file with that ending, PowerShell runs it through cmd (no execution policy),
and sh takes any name. The cmd part only finds Git's bash, or installs Git, and hands over the same file. So each rule
exists once, in sh. The price: Windows always needs Git. A pair of files would be simpler to read, but can drift apart.

**The format.** Flat keys, one line each: `need`, `get-NAME`, `prepare`, `run`, `check`. RUNME knows the package names
of git, go, node, npm and uv, so a project does not repeat them. An awk program of 30 lines reads the section. It is
YAML, but a small part of it: two spaces, key, colon, space, plain text. RUNME refuses everything else with the line
number and a remedy: quotes at the start, lists, blocks, anchors, tabs, `: ` or ` #` in the text, unknown and double
keys. A small reader that guesses reads such lines wrongly and says nothing. The tests compare it with PyYAML.
`$here` needs no quotes, because word splitting is off for the run line.

**No file, no section, no `run:`.** RUNME stops with exit code 2 and says what to write. It does not guess from other files,
and it looks only in its own folder.

**`prepare` runs at each start.** You always run what is on the disk, and RUNME keeps no record of what it did. Go, uv
and node need about a second or less when nothing changed. Its input is empty and its output goes to stderr.

**The words.** All words go to the tool. Only when the first word is `--runme` the next one is RUNME's: `setup`,
`update`, `update-runme`. So SE keeps `RUNME setup install`. On Windows the words travel in a variable, and RUNME splits
them by Windows' rules: Git's bash would expand `*` and drop a `'`.

**The look for new versions.** Once a day, in the background, and the next start tells you. The tool's source is the branch
this clone follows: a commit there that this clone lacks is news. This needs no tags, no GitHub API and no login, and SE's
old tag v24.0.0 does no harm. RUNME's own source is its repository, at the highest tag `v<number>`. The address is in the
file, not in the section, so a project cannot point it elsewhere. No look in CI, without a terminal, with
`RUNME_NO_CHECK=1` (a person) or `check: off` (a project). Every failure is silent. git sends no data about you; the
server sees your address.

**The updates.** `update` needs a clean clone. It pulls fast-forward only, then the new RUNME prepares the new version.
When that fails, the clone goes back. `update-runme` fetches the tag, checks version and syntax, and renames the new file
over the old one. It is for the maintainer, who reads the diff and commits it. A user gets RUNME with the tool.

**Left out.** Versions of programs (the tool says it best), a question before an install (each command is printed first),
removal, and copies without git: a ZIP has no look and no `update`.
