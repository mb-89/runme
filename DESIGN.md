# Design

**What it is.** RUNME installs what is missing, prepares the tool, and becomes the tool. It is no version manager, no
task runner and no installer of SE. A test holds it at 200 lines.

**One file, `RUNME.cmd`.** cmd runs only a file with that ending, PowerShell runs it through cmd (no execution policy),
and sh takes any name. The cmd part only finds Git's bash, or installs Git, and hands over the same file. So each rule
exists once, in sh. The price: Windows always needs Git. A pair of files would be simpler to read, but can drift apart.

**The format.** Three keys, one line each: `need`, `prepare`, `run`. RUNME knows the package names of git, go, node, npm
and uv, so a project does not repeat them. An awk program of 30 lines reads the section. It is YAML, but a small part of
it: two spaces, key, colon, space, plain text. RUNME refuses everything else with the line number and a remedy. A small
reader that guesses reads such lines wrongly and says nothing. The tests compare it with PyYAML.

**One rule for both command lines.** A variable is one word, `*` stays `*`, and a variable that is not set is empty. So
`$here` needs no quotes, also in a folder with a space. `run` is one program, since RUNME becomes that program and adds
your words at its end. RUNME refuses `;`, `&` and `|` there: a second command would be lost without a word.

**Names.** RUNME's own variables and functions start with `_`, so the tool gets your variables as you set them. The one
exception is `here`, which RUNME sets for the tool too.

**No file, no section, no `run:`.** RUNME stops with exit code 2 and says what to write. It does not guess from other files,
and it looks only in its own folder. A link to `RUNME.cmd` starts the tool the link points to.

**`prepare` runs at each start.** You always run what is on the disk, and RUNME keeps no record of what it did. Go, uv
and node need about a second or less when nothing changed. Its input is empty and its output goes to stderr.

**What the tool inherits on Windows.** RUNME sets `MSYS_NO_PATHCONV` and `MSYS2_ARG_CONV_EXCL`, so that Git's bash does
not change the word `/x` into a path. A tool that starts a shell for the person removes both first. Git's bash sets `HOME`
from `HOMEDRIVE` and `HOMEPATH`. A tool that looks for the person's folder reads `USERPROFILE`.

**No lock.** A lock around `prepare` does not help: the first start already reads the tool when the second one writes it.
So the rule is for `prepare`: write nothing when nothing changed, and put a new file in its place with `mv`. `go build`
writes nothing when nothing changed. Such a tool also starts from a folder you cannot write.

**`RUNME_WORD` for `prepare`.** Some tools keep a part of themselves in another place. RUNME cannot know this. So `prepare`
finds `RUNME_WORD=install` in an install and in an update, and puts that part there. At a start of the tool it is empty.

**The output of an install.** RUNME prints one line for each program it installs. What the package manager says shows only
when the program is still missing after it.

**The words.** `install` and `update` are RUNME's when they stand first. All other words go to the tool, so a tool cannot
have a command of these two names. On Windows the words travel in a variable, and RUNME splits them by Windows'
rules: Git's bash would expand `*` and drop a `'`.

**The look for new versions.** Once a day, in the background, and the next start tells you. The tool's source is the branch
this clone follows: a commit there that is not in what this clone has checked out is news. This needs no tags, no GitHub API and no login.
RUNME's own source is its repository, at the highest tag `v<number>` of at most four digits. The address is in the file,
not in the section, so a project cannot point it elsewhere. A new RUNME is told once for each version, without a command:
only the tool's maintainer can take it, and a user gets it with the tool. The look never asks for a password, gives up
after 10 seconds of silence, and never stops the tool. git sends no data about you; the server sees your address.

**The dry run.** `update --dry-run` looks now and prints a line when `update` has something to take, else nothing. A program
can ask it: SE does, and shows a star. It names the commit that it was installed from: the clone can be newer than the
installed program, when somebody pulled by hand. No network is no line, and git's words on stderr. The line does not come where somebody
works: with changed files, or a commit of your own on the branch. A new RUNME is not in it, for `update` does not take that.

**A copy at a tag.** It follows no branch (`git switch --detach v1`), so the look takes the default branch of origin. There
`update` refuses, for it moves no copy off a tag by itself. The refusal and the dry run name the two commands that do.

**The update.** `update` needs a clone without changes. It pulls fast-forward only, then the new RUNME prepares the new
version. When that fails, or you stop it, the clone goes back, and the version
stays news: the next try can work.

**A new RUNME** is one file to copy, so RUNME has no word for it.

**SE.** `se.yaml` is SE's file, and two things in SE must change before a project on a machine with SE uses RUNME:

- SE today warns about each key of the section and tells you to remove it. Remedy: one word in `se/internal/settings/resolve.go`.
- SE takes every repository with a `se.yaml` as an SE project. Remedy: a `se.yaml` with only `runme:` is none.

**Left out.** Versions of programs (the tool says it best), a question before an install (each command is printed first),
removal, and copies without git: a ZIP has no look for the tool and no `update`.

**Known limits.** Each is rare, and its repair would cost more lines than it is worth.

- A program that rewrites `se.yaml` may fold long lines. RUNME then refuses the file. Write the section by hand.
- A quoted text of another section that goes on at the start of a line with `runme:` is read as the section.
- RUNME knows only the package names above. Where a program and its package differ, install it in `prepare`.
- Two first starts at once on a new machine: apt waits, but a start may still refuse. The next start works.
- `git clone --depth 1 --branch v1` brings no other branch, so the `git switch` that RUNME names fails there. Clone again.
- `kill -9` during an update leaves the new version. Every commit counts as news, a typo too.
- A start with stderr closed (`2>&-`) and a `prepare` line fails. `2>/dev/null` works.
- macOS has stand-ins for `git` and `python3` that open an install window, Windows has one for `python3`. RUNME probably
  takes them as installed. Nobody tried it.
