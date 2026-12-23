"""The tests of RUNME.cmd: python3 test/run.py [part of a case's name]

Each case runs the real RUNME.cmd in a folder of its own, with a home of its own, under every sh and awk this machine
has. The package managers, sudo, curl and uname are fakes; the PATH holds nothing else than them and the tools RUNME
may use. The network is a git repository on this disk, which git's insteadOf puts in the place of the real address.
On Windows other cases run: RUNME.cmd from cmd, PowerShell and Git's bash, with the real Git.
"""
import concurrent.futures
import http.server
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNME = (ROOT / "RUNME.cmd").read_bytes()
SOURCE = "https://github.com/mb-89/runme"
VERSION = int(re.search(rb"^_?version=(\d+)$", RUNME, re.M)[1])
WINDOWS = os.name == "nt"
TOOLS = ("awk cat chmod cksum cp cut date dirname env git grep head mkdir mv readlink rm sed sh sleep sort tail touch tr "
         "ls").split()
TOOL = '#!/bin/sh\necho "pwd=$(pwd)"\nfor a in "$@"; do printf "[%s]\\n" "$a"; done\nexit "${TOOL_EXIT:-0}"\n'
# A package manager that writes down each call, and "installs" a word of its line as a program.
MANAGER = """#!/bin/sh
echo "NAME $*" >>"$HOME/calls"
[ ! -e "$HOME/NAME-fails" ] || exit 3
[ ! -e "$HOME/no-list" ] || case "$*" in *update*) rm "$HOME/no-list"; exit ;; *) echo "E: Unable to locate package"; exit 100 ;; esac
echo "NAME says hi"
for p in "$@"; do case $p in -* | install | update | winget | 300 | *[!A-Za-z0-9.-]*) continue ;; esac
  printf '#!/bin/sh\\necho "%s ran"\\n' "$p" >"$HOME/.local/bin/$p"; chmod +x "$HOME/.local/bin/$p"; done
"""


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())
    path.chmod(0o755)


class Box:
    """A project with RUNME and a tool in a folder with a space in its name, a home, and a PATH of its own."""

    def __init__(self, folder, shell="sh", awk="awk"):
        self.shell, self.awk = shell, awk
        self.folder, self.project, self.home, self.bin = folder, folder / "my! project", folder / "home", folder / "bin"
        (self.home / ".local/bin").mkdir(parents=True)
        self.project.mkdir()
        self.bin.mkdir()
        script(self.project / "RUNME.cmd", RUNME.decode())
        script(self.project / "tool", TOOL)
        if WINDOWS:
            return
        self.next = folder / "next"  # a tool may be a wrapper that starts the next one of its name on the PATH
        self.next.mkdir()
        for name in TOOLS:
            real = [f"{d}/{name}" for d in os.environ["PATH"].split(":") if os.access(f"{d}/{name}", os.X_OK)]
            for place, program in zip((self.bin, self.next), {"sh": [shell], "awk": [awk]}.get(name, real)):
                if " " in program:
                    script(place / name, f'#!/bin/sh\nexec {program} "$@"\n')
                else:
                    (place / name).symlink_to(program)
        script(self.bin / "uname", '#!/bin/sh\necho "${UNAME:-Linux}"\n')
        script(self.bin / "id", '#!/bin/sh\necho "${ID:-0}"\n')
        script(self.bin / "sudo", '#!/bin/sh\necho "sudo $*" >>"$HOME/calls"\n[ "$1" != -n ] || shift\nexec "$@"\n')

    def yaml(self, *lines):
        (self.project / "se.yaml").write_bytes(("runme:\n" + "".join(f"  {x}\n" for x in lines)).encode())

    def fake(self, *names):
        for name in names:
            script(self.bin / name, MANAGER.replace("NAME", name))

    def env(self, **more):
        return {"PATH": f"{self.bin}:{self.folder}/next", "HOME": str(self.home), "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t", **more}

    def run(self, *args, cwd=None, stdin=subprocess.DEVNULL, project=None, **env):
        command = [*self.shell.split(), str((project or self.project) / "RUNME.cmd"), *args]
        extra = {"input": stdin, "stdin": None} if isinstance(stdin, str) else {"stdin": stdin}
        return subprocess.run(command, cwd=cwd or self.folder, env=self.env(**env), text=True, capture_output=True,
                              timeout=60, **{k: v for k, v in extra.items() if v is not None})

    def terminal(self, *args, project=None, stdin=None, **env):
        """Runs in a terminal that closes when the tool ends; answers what the terminal shows."""
        import fcntl
        import pty
        import termios
        leader, follower = pty.openpty()
        shown = bytearray()

        def read():  # to the mark; macOS closes the terminal with the tool, so there it reads to the end
            try:
                while not shown.endswith(b"\0") and (part := os.read(leader, 65536)):
                    shown.extend(part)
            except OSError:
                pass
        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        done = subprocess.run([*self.shell.split(), str((project or self.project) / "RUNME.cmd"), *args], cwd=self.folder,
                              env=self.env(**env), stdin=follower if stdin is None else stdin, stdout=subprocess.PIPE, stderr=follower, timeout=60,
                              start_new_session=True, preexec_fn=lambda: fcntl.ioctl(2, termios.TIOCSCTTY, 0))
        try:
            os.write(follower, b"\0")
        except OSError:
            pass
        os.close(follower)
        reader.join(10)
        assert not reader.is_alive(), "the terminal did not end"
        os.close(leader)
        done.shown = shown.decode().rstrip("\0").replace("\r\n", "\n")
        return done

    def calls(self):
        log = self.home / "calls"
        return log.read_text().splitlines() if log.exists() else []

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.project, env={**os.environ, **self.env(PATH=os.environ["PATH"])},
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, folder, message="c", **files):
        for name, text in files.items():
            script(folder / {"runme": "RUNME.cmd", "yaml": "se.yaml"}.get(name, name), text)
        self.git("add", "-A", cwd=folder)
        self.git("commit", "-qm", message, cwd=folder)

    def published(self, *lines):
        """The project as a clone of a repository of its own; answers the repository's folder."""
        origin = self.folder / "origin"
        self.yaml(*(lines or ("run: sh $here/tool",)))
        shutil.move(self.project, origin)
        self.git("init", "-qb", "main", cwd=origin)
        self.commit(origin)
        self.git("clone", "-q", str(origin), str(self.project), cwd=self.folder)
        return origin

    def source(self, *versions):
        """The repository of RUNME, with a tag for each version."""
        folder = self.folder / "source"
        folder.mkdir()
        self.git("init", "-qb", "main", cwd=folder)
        for v in versions:
            self.commit(folder, runme=RUNME.decode().replace(f"version={VERSION}\n", f"version={v}\n"), v=str(v))
            self.git("tag", f"v{v}", cwd=folder)
        self.address(str(folder))

    def address(self, place):
        self.git("config", "--global", f"url.{place}.insteadOf", SOURCE, cwd=self.folder)

    def news(self, wait=True):
        """Waits for the look in the background, then answers what it left."""
        cache = self.home / ".cache/runme"
        for _ in range(100):
            files = [f for f in cache.glob("*") if f.suffix == ""] if cache.exists() else []
            if files or not wait:
                return files[0].read_text().strip() if files else None
            time.sleep(0.05)
        raise AssertionError("the look did not end")

    def told(self, **env):
        """What the next start says after a look that is due now."""
        self.tomorrow()
        self.terminal(**env)
        self.news()
        return self.terminal(**env).shown

    def tomorrow(self):
        for f in (self.home / ".cache/runme").glob("*.day"):
            f.write_text("2000-01-01\n")


def refused(done, *words):
    assert done.returncode == 2 and done.stdout == "", (done.returncode, done.stdout, done.stderr)
    last = done.stderr.splitlines()[-1]
    assert last.startswith("RUNME: refused: ") and "; remedy: " in last, done.stderr
    for word in words:
        assert word in last, (word, last)


# --- the start ---

WORDS = ["a b", 'say "hi"', "it's", "", "*", "$HOME", "--", "-x", "--runme", "\\", "a\\b", "`id`", "/x", "!", "%PATH%"]


def case_every_word_reaches_the_tool_and_runme_is_silent(box):
    box.yaml("need: sh", "run: sh $here/tool first 'a  b'")
    caller = box.folder / "caller"
    caller.mkdir()
    (caller / "file").touch()
    done = box.run(*WORDS, cwd=caller)
    assert done.stderr == "", done.stderr
    assert done.stdout.splitlines() == [f"pwd={caller.resolve()}", "[first]", "[a  b]", *(f"[{w}]" for w in WORDS)], done.stdout
    assert not (box.home / ".cache").exists(), "no look without a terminal"


def case_the_exit_code_and_stdin_are_the_tools(box):
    box.yaml("prepare: cat", "run: sh $here/tool")
    assert box.run(TOOL_EXIT="7").returncode == 7
    box.yaml("prepare: cat", "run: cat")
    assert box.run(stdin="for the tool").stdout == "for the tool", "prepare does not eat the input"


def case_prepare_runs_before_each_start_in_the_tools_folder_and_talks_on_stderr(box):
    box.yaml("prepare: echo ready; echo x >>made", "run: cat $here/made")
    assert box.run().stdout == "x\n"
    done = box.run()
    assert (done.stdout, done.stderr) == ("x\nx\n", "ready\n")
    box.yaml("prepare: echo why; false", "run: sh $here/tool")
    refused(box.run(), "prepare", "echo why; false")


def case_runmes_own_words(box):
    box.yaml("prepare: touch made", "run: sh $here/tool")
    done = box.run("install")
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "") and (box.project / "made").exists()
    for words in (["install", "x"], ["update", "x"], ["update", "--dry-run", "x", "y"]):
        refused(box.run(*words), "the words are install, update and update --dry-run")
    for words in (["setup"], ["x", "install"], ["--runme", "update"], ["--dry-run"], ["install x"]):
        assert box.run(*words).stdout.splitlines()[1:] == [f"[{w}]" for w in words], "every other word is the tool's"


def case_prepare_knows_when_the_person_installs_or_updates(box):
    origin = box.published("prepare: echo word=$RUNME_WORD", "run: env")
    done = box.run(RUNME_WORD="install")
    assert done.stderr == "word=\n", ("a start, also one inside the prepare of another tool", done.stderr)
    assert box.run("install").stderr == "word=install\n"
    box.commit(origin, more="x")
    assert box.run("update").stderr.startswith("word=install\nRUNME: this tool is now of ")


def case_the_tool_gets_the_persons_variables(box):
    names = sorted({*re.findall(r"\b([a-z]+)=", RUNME.decode()), *"version source p new old run word news how pm IFS".split()} - {"here", "bash"})
    script(box.project / "tool", "#!/bin/sh\nenv\n")
    box.yaml("need: sh", "prepare: true", "run: sh $here/tool")
    got = box.run(**{n: "mine" for n in names if n != "IFS"}).stdout.splitlines()
    lost = [n for n in names if n != "IFS" and f"{n}=mine" not in got]
    assert not lost and f"here={box.project}" in got, (lost, got)


def case_every_line_has_the_same_rules(box):
    """$here is one word without quotes, a star stays a star, and a variable that is not set is empty."""
    script(box.project / "show", "#!/bin/sh\nfor a in \"$@\"; do echo \"[$a]\"; done\n")
    line = "sh $here/show $here/a $V x*y $NOT_SET z"
    (box.project / "xy").touch()
    want = f"[{box.project}/a]\n[1 2]\n[x*y]\n[z]\n"
    box.yaml(f"prepare: {line}", f"run: {line}")
    done = box.run(cwd=box.project, V="1 2")
    assert (done.stdout, done.stderr) == (want, want), (done.stdout, done.stderr)


def case_run_is_one_program(box):
    for line in ("sh $here/tool a && sh $here/tool b", "sh $here/tool; true", "sh $here/tool | cat", "A=1 sh $here/tool", "cd x", "exec sh"):
        box.yaml(f"run: {line}")
        refused(box.run(), "se.yaml, line 2: ", "run: takes one program", "env NAME=value")
    box.yaml("run: env TOOL_EXIT=5 sh $here/tool a=b")
    assert box.run().returncode == 5


def case_a_link_to_runme_starts_the_tool(box):
    box.yaml("run: sh $here/tool")
    links = box.folder / "links"
    (links / "in").mkdir(parents=True)
    (links / "RUNME.cmd").symlink_to("in/second")
    (links / "in/second").symlink_to(box.project / "RUNME.cmd")
    done = box.run("a", project=links)
    assert done.stdout.endswith("[a]\n"), done.stderr
    done = subprocess.run([*box.shell.split(), "RUNME.cmd", "b"], cwd=links, env=box.env(), capture_output=True, text=True)
    assert done.stdout.endswith("[b]\n"), done.stderr


def case_runme_with_windows_line_ends_says_so(box):
    box.yaml("run: sh $here/tool")
    (box.project / "RUNME.cmd").write_bytes(RUNME.replace(b"\n", b"\r\n"))
    refused(box.run(), "Windows line ends", ".gitattributes")


def case_runme_may_be_written_over_while_it_runs(box):
    (box.project / "longer").write_bytes(RUNME.replace(b"\n::SH\n", b"\n::SH\n# " + b"longer " * 13 + b"\n"))
    box.yaml("prepare: cat longer >RUNME.cmd", "run: sh $here/tool")
    for _ in range(2):
        done = box.run("a")
        assert done.stdout.endswith("[a]\n") and done.stderr == "", done.stderr


# --- the programs ---

APT = "apt-get -o DPkg::Lock::Timeout=300 install -y -q "  # waits while another start installs

def case_apt_as_root_without_sudo_then_the_tool(box):
    box.fake("apt-get", "dnf")
    box.yaml("need: sh hello", "run: hello")
    done = box.run()
    assert (done.returncode, done.stdout) == (0, "hello ran\n"), done.stderr
    assert box.calls() == [APT + "hello"]
    assert done.stderr == f"RUNME: installing hello: env DEBIAN_FRONTEND=noninteractive {APT}hello || {{ apt-get update -q; env DEBIAN_FRONTEND=noninteractive {APT}hello; }}\n", \
        "one line for each program: what the manager says shows only when the program is still missing"
    assert box.run().stderr == "", "the next start installs nothing"


def case_apt_without_a_package_list_updates_it_once(box):
    box.fake("apt-get")
    (box.home / "no-list").touch()
    box.yaml("need: hello", "run: hello")
    done = box.run()
    assert done.returncode == 0 and "Unable to locate" not in done.stderr, done.stderr
    assert box.calls() == [APT + "hello", "apt-get update -q", APT + "hello"]


def case_a_failed_install_shows_what_the_manager_said(box):
    script(box.bin / "apt-get", '#!/bin/sh\necho "out $*"\nprintf "%s\\n" "E: no space \\new left" >&2\nexit 100\n')
    box.yaml("need: hello", "run: hello")
    done = box.run()
    refused(done, "hello is still missing", "read the message above")
    lines = done.stderr.splitlines()
    assert lines[1:-1] == [f"out {APT[8:]}hello", r"E: no space \new left", "out update -q", r"E: no space \new left", f"out {APT[8:]}hello", r"E: no space \new left"], lines


def case_sudo_asks_only_at_a_terminal(box):
    box.fake("apt-get")
    box.yaml("need: hello", "run: hello")
    (box.home / "apt-get-fails").touch()
    refused(box.run(ID="1000"), "hello is still missing", "read the message above")
    assert box.calls()[0].startswith("sudo -n env ")
    (box.home / "apt-get-fails").unlink()
    (box.home / "calls").unlink()
    box.env = lambda real=box.env, **more: real(**{"ID": "1000", "CI": "1", **more})
    assert box.terminal(stdin=subprocess.DEVNULL).returncode == 0
    assert box.calls()[0].startswith("sudo env "), "sudo asks at the terminal, also when the input is a file"


def case_each_manager_has_its_own_package_names(box):
    for manager, want in {"apt-get": ["golang-go", "nodejs", "npm"], "dnf": ["golang", "nodejs", "npm"],
                          "brew": ["go", "node", "node", "uv"]}.items():
        inner = box.folder / manager
        inner.mkdir()
        one = Box(inner, box.shell, box.awk)
        one.fake(manager)
        for name in ("go", "node", "npm", "uv")[:len(want)]:
            one.yaml(f"need: {name}", "run: true")
            one.run()
        got = [c.split()[-1] for c in one.calls()]
        assert got == want, (manager, got)


def case_uv_comes_from_its_own_installer_with_curl_first(box):
    # As the real installer does it, the place follows XDG_DATA_HOME when nobody names one.
    script(box.folder / "uv.sh", 'd=${UV_INSTALL_DIR:-$XDG_DATA_HOME/../bin}\nmkdir -p "$d"\nprintf "#!/bin/sh\\necho uv ran\\n" >"$d/uv"; chmod +x "$d/uv"\n')
    script(box.folder / "curl", f'#!/bin/sh\necho "curl $*" >>"$HOME/calls"\ncat "{box.folder}/uv.sh"\n')
    script(box.bin / "apt-get", f'#!/bin/sh\necho "apt-get $*" >>"$HOME/calls"\ncp "{box.folder}/curl" "$HOME/.local/bin/curl"\n')
    box.yaml("need: uv", "run: uv")
    done = box.run(XDG_DATA_HOME=str(box.home / "data/share"))
    assert done.stdout == "uv ran\n", done.stderr
    assert box.calls() == [APT + "curl", "curl -LsSf https://astral.sh/uv/install.sh"]


def case_a_program_with_the_name_of_a_part_of_runme_is_missing_too(box):
    names = {*re.findall(r"(?m)^_?([a-z]+)\(\)", RUNME.decode()), "die", "look", "get"}
    for name in names:
        box.yaml(f"need: {name}", "run: sh $here/tool")
        refused(box.run(), f"{name} is missing")


def case_no_way_to_install_says_so_and_does_not_run_the_tool(box):
    box.yaml("need: hello", "run: sh $here/tool")
    refused(box.run(), "hello is missing", "install hello, then run RUNME again")


def case_winget_then_the_path_of_the_registry(box):
    script(box.bin / "winget", '#!/bin/sh\necho "winget $*" >>"$HOME/calls"\nmkdir -p "$HOME/later"\ncp "$HOME/../my! project/tool" "$HOME/later/go"\n')
    script(box.bin / "cygpath", '#!/bin/sh\ncase $1 in -m) echo "$2" ;; -p) echo "$HOME/later" ;; esac\n')
    script(box.bin / "powershell", '#!/bin/sh\nprintf "C:\\\\later\\r\\n"\n')
    box.yaml("need: go", "run: go $here")
    done = box.run(UNAME="MINGW64_NT-10.0", RUNME_LINE='"a b" *')
    assert done.stdout.splitlines()[1:] == [f"[{box.project}]", "[a b]", "[*]"], done.stderr
    assert box.calls() == ["winget install --id GoLang.Go -e --source winget --accept-package-agreements --accept-source-agreements"]
    done = box.run(UNAME="MINGW64_NT-10.0")
    assert (done.returncode, done.stderr, len(box.calls())) == (0, "", 1), ("the same terminal again", done.stderr)
    box.yaml("need: hello", "run: hello")
    refused(box.run(UNAME="MSYS_NT-10.0"), "hello is missing")


def case_the_words_of_the_batch_part_split_as_windows_splits_them(box):
    script(box.bin / "cygpath", '#!/bin/sh\necho "$2"\n')
    box.yaml("run: sh $here/tool")
    lists = [WORDS, ["a b\\", 'x\\"y', "c:\\dir name\\", '"', "\\\\host\\x", "tab\there", "é &|<>^"], ["one"]]
    for line, want in [*((subprocess.list2cmdline(words), words) for words in lists),
                       ('  a  "b""c d"  it\'s "un closed', ["a", 'b"c d', "it's", "un closed"]), ("", [])]:
        done = box.run(UNAME="MINGW64_NT-10.0", RUNME_LINE=line)
        assert done.stdout.splitlines()[1:] == [f"[{w}]" for w in want], (line, done.stdout, done.stderr)


# --- the section ---

READ = {
    "plain": "runme:\n  run: sh $here/tool a\n",
    "among others": "# a file\nproject:\n  name: x\n  run: no\n\nrunme: # RUNME\n  # a comment\n\n# another\n  run: sh $here/tool a#b c:d\nsteps:\n  run: |\n    no\n",
    "windows line ends": "runme:\r\n  need: sh\r\n  run: sh $here/tool a\r\n",
    "more spaces": "---\nrunme:  \n  run:    sh $here/tool \"a  b\" 'c' {d} [e], =f\n",
    "a byte order mark": "\ufeffrunme:\n  run: sh $here/tool a\n",
    "no last line end": "runme:\n  need: sh\n  run: sh $here/tool a",
}
BAD = {
    "a quote": ("runme:\n  run: \"sh\"\n", 2, "plain text"),
    "a single quote": ("runme:\n  run: 'sh'\n", 2, "plain text"),
    "a block": ("runme:\n  run: |\n    sh\n", 2, "plain text"),
    "a folded block": ("runme:\n  run: >-\n    sh\n", 2, "plain text"),
    "a list": ("runme:\n  run: x\n  need: [git, uv]\n", 3, "plain text"),
    "a list below": ("runme:\n  need:\n    - git\n", 2, "key: text"),
    "a map": ("runme:\n  run: {a: b}\n", 2, "plain text"),
    "an anchor": ("runme:\n  run: &x sh\n", 2, "plain text"),
    "an alias": ("runme:\n  run: *x\n", 2, "plain text"),
    "a tag": ("runme:\n  run: !!str sh\n", 2, "plain text"),
    "a comment after the text": ("runme:\n  run: sh # start\n", 2, "plain text"),
    "a comment as the text": ("runme:\n  run: # start\n", 2, "plain text"),
    "a colon and a space": ("runme:\n  run: echo a: b\n", 2, "plain text"),
    "a colon at the end": ("runme:\n  run: echo a:\n", 2, "plain text"),
    "a tab in the text": ("runme:\n  run: echo\ta\n", 2, "plain text"),
    "a tab before the key": ("runme:\n\trun: sh\n", 2, "key: text"),
    "four spaces": ("runme:\n    run: sh\n", 2, "key: text"),
    "one space": ("runme:\n run: sh\n", 2, "key: text"),
    "text on a second line": ("runme:\n  run: sh\n    tool\n", 3, "key: text"),
    "no text": ("runme:\n  run:\n", 2, "key: text"),
    "no space after the colon": ("runme:\n  run:sh\n", 2, "key: text"),
    "a space before the colon": ("runme:\n  run : sh\n", 2, "key: text"),
    "an unknown key": ("runme:\n  run: sh\n  build: x\n", 3, "build"),
    "a quoted key": ("runme:\n  \"run\": sh\n", 2, "does not know"),
    "a key twice": ("runme:\n  run: a\n  run: b\n", 3, "twice"),
    "a second section": ("runme:\n  run: a\nrunme:\n  run: b\n", 3, "second section"),
    "a section on one line": ("x: 1\nrunme: {run: sh}\n", 2, "cannot read"),
    "a quoted section": ("\"runme\":\n  run: sh\n", 1, "cannot read"),
    "a version": ("runme:\n  need: node>=18\n", 2, "names of programs"),
    "a sign that hides text in a terminal": ("runme:\n  run: sh evil\x1b[2K\n", 2, "plain text"),
    "a lone carriage return": ("runme:\n  run: sh evil\rgood\n", 2, "plain text"),
}


def case_the_section_reads_as_yaml_reads_it(box):
    try:
        import yaml
    except ImportError:
        yaml = None
        skipped.add("the comparison with a real YAML reader (no PyYAML here)")
    for name, text in READ.items():
        (box.project / "se.yaml").write_bytes(text.encode())
        done = box.run()
        assert done.returncode == 0 and done.stderr == "", (name, done.stderr)
        if yaml:
            line = yaml.safe_load(text.encode())["runme"]["run"]
            want = subprocess.run(["sh", "-c", line.replace("$here/tool", '"$T"')], env={**box.env(), "T": str(box.project / "tool")},
                                  cwd=box.folder, text=True, capture_output=True).stdout
            assert done.stdout == want, (name, done.stdout, want)


def case_other_yaml_is_refused_with_its_line_and_a_remedy(box):
    for name, (text, line, word) in BAD.items():
        (box.project / "se.yaml").write_bytes(text.encode())
        done = box.run()
        refused(done, f"se.yaml, line {line}: ", word)
        assert done.stderr.count("\n") == 1, (name, done.stderr)


def case_no_file_no_section_no_run(box):
    refused(box.run(), "no se.yaml (not .yml)", "write one")
    (box.project / "se.yaml").write_text("project:\n  name: x\n")
    refused(box.run(), "no section runme:", "add the line")
    box.yaml("need: git")
    refused(box.run(), "no line run:", "add a line")


# --- the look for new versions ---

def newer(box, origin, has=None):
    """The word on the newest commit of origin, for a tool of the commit has. Only a clone that fetched it has its day."""
    day = lambda c, cwd=None: box.git("show", "-s", "--format=%cs", c, cwd=cwd)
    known = subprocess.run(["git", "cat-file", "-e", box.git("rev-parse", "HEAD", cwd=origin)], cwd=box.project, capture_output=True)
    there = "" if known.returncode else f", of {day('HEAD', origin)}"
    return f"RUNME: this tool has a newer version{there}; this one is of {day(has or 'HEAD')}; to take it: RUNME.cmd update\n"


def case_a_new_version_is_told_once_at_the_next_start(box):
    origin = box.published()
    box.source(VERSION)
    assert box.terminal().shown == "" and box.news(), "nothing is new"
    box.commit(origin, more="x")
    box.terminal()
    time.sleep(0.2)
    assert box.terminal().shown == "", "one look a day"
    box.tomorrow()
    assert box.terminal().shown == "", "the start does not wait for the look"
    box.news()
    second = box.terminal("w")
    assert second.shown == newer(box, origin), second.shown
    assert second.stdout.decode().endswith("[w]\n") and second.returncode == 0
    assert box.terminal().shown == "", "told once"
    assert box.git("rev-parse", "HEAD") != box.git("rev-parse", "HEAD", cwd=origin), "nothing changed by itself"


def case_a_new_runme_is_told_once_and_as_the_maintainers_work(box):
    box.yaml("run: sh $here/tool")
    box.source(VERSION, VERSION + 1, VERSION + 9)
    shown = box.told()
    assert shown == f"RUNME: version {VERSION + 9} of RUNME is out, this is {VERSION}; for the maintainer of this tool: {SOURCE}\n", shown
    assert box.told() == "", "once for each version"
    box.git("tag", f"v{VERSION + 10}", cwd=box.folder / "source")
    assert f"version {VERSION + 10} of RUNME" in box.told()


def case_only_a_release_of_runme_counts(box):
    box.yaml("run: sh $here/tool")
    box.source(VERSION, VERSION + 1)
    for tag in ("v99999999999999999999", "v20261222", "v7-rc1", "v2.0", "x/refs/tags/v99", "x/v98"):
        box.git("tag", tag, cwd=box.folder / "source")
    box.git("branch", "x/refs/tags/v99", cwd=box.folder / "source")
    assert f"version {VERSION + 1} of RUNME" in box.told()


def case_no_news_about_what_this_clone_has(box):
    origin = box.published()
    box.source(VERSION)
    box.git("branch", "x/refs/heads/main", cwd=origin)
    assert box.told() == "", "another branch whose name ends the same"
    box.commit(origin, more="x")
    box.tomorrow()
    box.terminal()
    box.news()
    box.git("pull", "-q")
    assert box.terminal().shown == "", "taken by hand after the look"
    box.git("commit", "-q", "--amend", "-m", "mine")
    assert box.told() == "", "changed here after it was taken"


def case_the_look_never_stops_the_tool(box):
    box.published()
    box.source(VERSION + 1)
    box.terminal()
    box.news()
    (box.bin / "rm").unlink()
    script(box.bin / "rm", "#!/bin/sh\necho no >&2\nexit 1\n")
    assert box.terminal("a").returncode == 0, "the news cannot be removed"
    news = next(f for f in (box.home / ".cache/runme").iterdir() if f.suffix == "")
    news.unlink()
    (news / "x").mkdir(parents=True)
    done = box.terminal("a")
    assert done.returncode == 0 and done.stdout.endswith(b"[a]\n"), "the news cannot be read"


def case_the_look_asks_nobody_and_uses_the_clones_ssh(box):
    class Login(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="x"')
            self.end_headers()
            asked.append(self.headers.get("Authorization"))

        def log_message(self, *_):
            pass
    asked = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Login)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    box.published()
    box.address(f"http://127.0.0.1:{server.server_port}/x")
    script(box.bin / "window", '#!/bin/sh\necho "$*" >>"$HOME/calls"\necho secret\n')
    script(box.bin / "myssh", '#!/bin/sh\necho "myssh $1 $2" >>"$HOME/calls"\nexit 1\n')
    box.git("config", "remote.origin.url", "ssh://host/x")
    box.git("config", "core.sshCommand", "myssh -mine")
    box.terminal(GIT_ASKPASS="window", SSH_ASKPASS="window")
    box.news()
    server.shutdown()
    assert asked == [None], asked
    assert set(box.calls()) == {"myssh -mine -oBatchMode=yes"}, box.calls()


def case_a_look_at_a_silent_server_ends(box):
    with socket.create_server(("127.0.0.1", 0)) as server:
        box.yaml("run: sh $here/tool")
        box.address(f"http://127.0.0.1:{server.getsockname()[1]}/x")
        begin = time.time()
        assert box.terminal().shown == "" and time.time() - begin < 5
        while not box.news(wait=False):
            assert time.time() - begin < 40, "the look goes on for good"
            time.sleep(0.2)


def case_no_look_when_it_is_off_in_ci_or_without_a_terminal(box):
    box.yaml("run: sh $here/tool")
    box.source(VERSION + 1)
    box.run()
    box.terminal(CI="true")
    box.terminal(RUNME_NO_CHECK="1")
    time.sleep(0.2)
    assert not (box.home / ".cache").exists()


def case_offline_or_slow_the_start_is_as_fast_and_silent(box):
    box.published()
    box.address(str(box.folder / "gone"))
    shutil.move(box.folder / "origin", box.folder / "moved")
    first = box.terminal()
    assert (first.returncode, first.shown) == (0, "") and box.news()
    box.tomorrow()
    (box.bin / "git").unlink()
    script(box.bin / "git", "#!/bin/sh\nsleep 3\n")
    begin = time.time()
    assert box.terminal().shown == ""
    assert time.time() - begin < 2, "the start waits for the network"
    shutil.rmtree(box.home / ".cache")
    (box.home / ".cache").write_text("no folder")
    assert box.terminal().shown == "", "no cache folder: no look and no word"


# --- the updates ---

def case_a_dry_run_says_what_update_would_take(box):
    origin = box.published("prepare: touch prepared", "run: sh $here/tool")
    box.source(VERSION + 1)
    def dry(*installed):
        done = box.run("update", "--dry-run", *installed, cwd=box.home)
        assert done.returncode == 0 and not (box.project / "prepared").exists() and not (box.home / ".cache").exists()
        return done.stdout, done.stderr
    assert dry() == ("", ""), "a new RUNME is not what update takes"
    box.commit(origin, more="x")
    assert dry() == dry() == (newer(box, origin), "")
    box.git("fetch", "-q")
    assert dry() == (newer(box, origin), ""), "an editor fetched it, and nobody took it"
    (box.project / "tool").write_text(TOOL + "# mine\n")
    assert dry() == ("", ""), "somebody works here"
    box.commit(box.project)
    assert dry() == ("", ""), "somebody's own commit is on the branch"
    box.git("reset", "-q", "--hard", "HEAD~")
    assert dry()[0] == newer(box, origin)
    assert box.run("update").returncode == 0
    (box.project / "prepared").unlink()
    assert dry() == ("", ""), "taken"
    was, now = (box.git("rev-parse", c) for c in ("HEAD~", "HEAD"))
    assert dry(now) == ("", ""), "the installed tool is of this commit"
    assert dry(was) == (newer(box, origin, was), ""), "somebody pulled by hand, and the installed tool is older"
    assert dry("0" * 40)[0].count("this one is of") == 0, "an installed tool of a commit that this clone does not know"
    shutil.move(origin, box.folder / "moved")
    out, err = dry()
    assert out == "" and err.startswith("fatal: "), "git says why there is no answer"
    box.git("checkout", "-qb", "mine")
    assert dry() == ("", ""), "this clone follows no branch"
    shutil.rmtree(box.project / ".git")
    assert dry() == ("", ""), "no clone"


def case_a_copy_at_a_tag_hears_of_the_new_version_and_how_to_take_it(box):
    origin = box.published()
    box.source(VERSION)
    box.git("branch", "-m", "main", "team/trunk", cwd=origin)  # the default branch needs not be main, and this clone never heard of it
    box.git("branch", "x/HEAD", cwd=origin)
    box.git("tag", "v1", cwd=origin)
    box.git("fetch", "-q", "--tags")
    box.git("switch", "-q", "--detach", "v1")
    dry = lambda *installed: (lambda done: (done.returncode, done.stdout, done.stderr))(box.run("update", "--dry-run", *installed))
    at, way = "this copy stands at a tag or a commit, not on a branch", "git switch team/trunk, then RUNME.cmd update"
    assert dry() == (0, "", ""), "the tag is the newest"
    refused(box.run("update"), at, way)
    box.commit(origin, more="x")
    word = newer(box, origin).replace("to take it: RUNME.cmd update", f"{at}; to take it: {way}")
    assert dry() == (0, word, "")
    assert dry(box.git("rev-parse", "HEAD")) == (0, word, ""), "a program names the commit that it was installed from"
    assert box.told() == word, "the look of the day says the same"
    was = box.git("rev-parse", "HEAD")
    done = box.run("update")
    refused(done, at, way)
    assert done.stderr.count("\n") == 1 and box.git("rev-parse", "HEAD") == was and box.git("branch", "--show-current") == ""
    box.git("commit", "-q", "--allow-empty", "-m", "mine")
    assert dry() == (0, "", ""), "somebody's own commit is on the tag"
    box.git("switch", "-q", "--detach", "v1")
    shutil.move(origin, box.folder / "moved")
    refused(box.run("update"), at, "git switch <the default branch>, then")
    shutil.move(box.folder / "moved", origin)
    box.git("fetch", "-q", "--prune")
    box.git("switch", "-q", "team/trunk")
    box.git("reset", "-q", "--hard", "v1")
    assert box.run("update").returncode == 0 and dry() == (0, "", "") and (box.project / "more").exists(), "the way works"


def case_update_takes_the_new_version_and_gets_it_ready(box):
    origin = box.published()
    box.commit(origin, yaml="runme:\n  prepare: echo new >made\n  run: cat $here/made\n")
    done = box.run("update")
    assert done.returncode == 0 and "this tool is now of" in done.stderr, done.stderr
    assert box.run().stdout == "new\n"
    assert box.run("update").returncode == 0, "a second update has nothing to do"


def case_an_update_that_fails_leaves_the_old_version_working(box):
    origin = box.published("prepare: cp tool built", "run: sh $here/built")
    (origin / "lock").write_text("1\n")
    box.commit(origin)
    assert box.run("update").returncode == 0
    old = box.git("rev-parse", "--short", "HEAD")
    box.commit(origin, lock="2\n", yaml="runme:\n  prepare: echo broken >built; echo 3 >lock; false\n  run: sh $here/built\n")
    refused(box.run("update"), "did not get ready; this clone is as it was")
    assert box.git("rev-parse", "--short", "HEAD") == old
    assert box.git("status", "--porcelain", "-uno") == "", "a tracked file that prepare changed is back too"
    assert box.run("old").stdout.endswith("[old]\n")
    assert box.told() == newer(box, origin), "a version that failed is still to take: the next try can work"
    box.commit(origin, yaml="runme:\n  run: |\n")
    refused(box.run("update"), "this clone is as it was")
    (box.project / "tool").write_text(TOOL + "# mine\n")
    refused(box.run("update"), "changed in this clone: tool")
    box.git("checkout", "-q", "tool")
    shutil.move(origin, box.folder / "moved")
    refused(box.run("update"), "git could not take the new version")
    assert box.run("old").stdout.endswith("[old]\n")
    shutil.rmtree(box.project / ".git")
    refused(box.run("update"), "not the top folder of a git clone")


def case_an_update_that_is_stopped_goes_back(box):
    origin = box.published()
    old = box.git("rev-parse", "HEAD")
    box.commit(origin, yaml="runme:\n  prepare: touch going; sleep 2; false\n  run: sh $here/tool\n")
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        run = subprocess.Popen([*box.shell.split(), str(box.project / "RUNME.cmd"), "update"], env=box.env(), cwd=box.folder,
                               stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, start_new_session=True,
                               preexec_fn=lambda: [signal.signal(n, signal.SIG_DFL) for n in (signal.SIGINT, signal.SIGHUP)])
        for _ in range(600):
            if (box.project / "going").exists():
                break
            time.sleep(0.05)
        os.killpg(run.pid, number)
        said = run.communicate(timeout=60)[1]
        assert run.returncode != 0 and box.git("rev-parse", "HEAD") == old, (number, said)
        assert box.run("old").stdout.endswith("[old]\n")
        (box.project / "going").unlink()


# --- the file ---

def case_the_file_keeps_the_rules_of_its_three_shells(box):
    text = RUNME.decode("ascii")
    assert "\r" not in text and "\t" not in text
    assert text.startswith(':<<"::SH"\n@echo off\n') and text.count("\n::SH\n") == 1
    batch = text.split("\n::SH\n")[0]
    assert not re.search(r"(?mi)^\s*:[a-z]|\bgoto\b|\bcall\b", batch), "cmd can miss a label in a file with LF line ends"
    assert batch.endswith("& exit /b !errorlevel!"), "cmd reads nothing more from a file that an update replaced"
    depth = 0
    for line in batch.splitlines()[1:]:
        code = re.sub(r'"[^"]*"', "", line)
        if not line.startswith("rem"):
            depth += code.count("(") - code.count(")")
            assert depth >= 0, line
    assert depth == 0
    assert os.access(ROOT / "RUNME.cmd", os.X_OK)
    assert re.search(r"(?m)^/RUNME\.cmd text eol=lf$", (ROOT / ".gitattributes").read_text())
    assert len(text.splitlines()) <= 200, "RUNME grew: move work into the tool"
    used = subprocess.run([*box.shell.split(), "-n", str(ROOT / "RUNME.cmd")], capture_output=True, text=True)
    assert used.returncode == 0 and used.stderr == "", used.stderr


# --- Windows ---

SHOW = "import json, os, sys\nprint(json.dumps([os.getcwd(), sys.argv[1:]]))\nsys.exit(int(os.environ.get('TOOL_EXIT', '0')))\n"


def windows_box(box):
    script(box.project / "show.py", SHOW)
    box.yaml("need: git", f"run: {Path(sys.executable).as_posix()} $here/show.py")
    return {**os.environ, "HOME": str(box.home), "USERPROFILE": str(box.home), "CI": "1"}


def answer(done, words, folder):
    assert done.returncode == 7, (done.returncode, done.stdout, done.stderr)
    cwd, got = json.loads(done.stdout)
    assert got == words, (got, words)
    assert os.path.samefile(cwd, folder), cwd


def windows_cmd_passes_every_word(box):
    env = windows_box(box)
    words = ["a b", 'say "hi"', "it's", "", "*", "--", "/x", "a\\b", "c:\\dir name\\", "a&b c", "!", "(x)", "100%"]
    line = subprocess.list2cmdline(words)
    done = subprocess.run(f'cmd /d /s /c ""{box.project}\\RUNME.cmd" {line}"', cwd=box.folder, env={**env, "TOOL_EXIT": "7"},
                          capture_output=True, text=True)
    answer(done, words, box.folder)


def windows_powershell_passes_every_word(box):
    env = windows_box(box)
    words = ["a b", "it's", "*", "/x", "a\\b", "-x", "(x)"]
    line = " ".join("'" + w.replace("'", "''") + "'" for w in words)
    for shell in ("powershell", "pwsh"):
        done = subprocess.run([shell, "-NoProfile", "-Command", f"& '{box.project}\\RUNME.cmd' {line}; exit $LASTEXITCODE"],
                              cwd=box.folder, env={**env, "TOOL_EXIT": "7"}, capture_output=True, text=True)
        answer(done, words, box.folder)


def windows_gits_bash_passes_every_word(box):
    env = windows_box(box)
    git = Path(shutil.which("git")).resolve().parents[1]
    words = ["a b", "*", "it's", "/x"]
    done = subprocess.run([str(git / "bin/bash.exe"), "-c", f'sh "$R" {shlex.join(words)}; exit $?'], cwd=box.folder,
                          env={**env, "TOOL_EXIT": "7", "R": (box.project / "RUNME.cmd").as_posix()}, capture_output=True, text=True)
    answer(done, words, box.folder)


def windows_a_missing_git_comes_from_winget(box):
    """An empty Program Files and a winget.exe that links the real Git into it."""
    env = windows_box(box)
    git = next(p for p in Path(shutil.which("git")).resolve().parents if (p / "bin/bash.exe").exists())
    program = 'class W { static int Main(string[] a) { var p = System.Diagnostics.Process.Start("cmd", "/c mklink /J \\"" + System.Environment.GetEnvironmentVariable("PROGRAMFILES") + "\\\\Git\\" \\"" + System.Environment.GetEnvironmentVariable("REAL_GIT") + "\\""); p.WaitForExit(); return p.ExitCode; } }'
    (box.folder / "w.cs").write_text(program)
    system = Path(os.environ["SystemRoot"])
    subprocess.run([str(system / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"), "/nologo", f"/out:{box.bin}\\winget.exe",
                    str(box.folder / "w.cs")], check=True)
    empty = box.folder / "Program Files"
    empty.mkdir()
    env.update(PROGRAMFILES=str(empty), PROGRAMW6432=str(empty), LOCALAPPDATA=str(empty), REAL_GIT=str(git), TOOL_EXIT="7",
               PATH=f"{system}\\System32")  # os.environ has its names in capitals on Windows
    start = f'cmd /d /s /c ""{box.project}\\RUNME.cmd" a"'
    done = subprocess.run(start, cwd=box.folder, env=env, capture_output=True, text=True)
    refused(done, "Git for Windows is missing", "install Git")
    assert "winget" in done.stderr.splitlines()[1], ("what cmd or winget said", done.stderr)
    env["PATH"] += f";{box.bin}"
    done = subprocess.run(start, cwd=box.folder, env=env, capture_output=True, text=True)
    assert done.returncode == 7 and '["a"]' in done.stdout and "installing Git" in done.stderr, (done.stdout, done.stderr)
    assert done.stderr.count("\n") == 1, ("what winget says when it brought Git", done.stderr)


def windows_an_update_may_replace_the_running_file(box):
    env = windows_box(box)
    shutil.move(box.project, box.folder / "origin")
    origin = box.folder / "origin"
    subprocess.run(["git", "init", "-qb", "main"], cwd=origin, check=True)
    (origin / ".gitattributes").write_bytes(b"RUNME.cmd text eol=lf\n")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    for text in (RUNME, RUNME.replace(b"@echo off\n", b"@echo off\nrem longer\nrem and longer\n")):
        (origin / "RUNME.cmd").write_bytes(text)
        subprocess.run([*git, "add", "-A"], cwd=origin, check=True)
        subprocess.run([*git, "commit", "-qm", "c"], cwd=origin, check=True)
        if not box.project.exists():
            subprocess.run(["git", "clone", "-q", str(origin), str(box.project)], check=True)
    done = subprocess.run(f'cmd /d /s /c ""{box.project}\\RUNME.cmd" update"', cwd=box.folder, env=env, capture_output=True, text=True)
    assert done.returncode == 0 and "this tool is now of" in done.stderr and "recognized" not in done.stderr, (done.returncode, done.stderr)
    assert b"rem longer" in (box.project / "RUNME.cmd").read_bytes()
    subprocess.run(["git", "switch", "-q", "--detach", "HEAD~"], cwd=box.project, check=True)
    start = lambda words: subprocess.run(f'cmd /d /s /c ""{box.project}\\RUNME.cmd" {words}"', cwd=box.folder, env=env, capture_output=True, text=True)
    way = "git switch main, then RUNME.cmd update"
    refused(start("update"), "this copy stands at a tag", way)
    done = start("update --dry-run")
    assert done.returncode == 0 and "this copy stands at a tag" in done.stdout and done.stdout.endswith(way + "\n"), (done.stdout, done.stderr)


# --- the runner ---

skipped = set()


def shells():
    """Each sh with each awk: the first sh meets every awk, the others the machine's own."""
    found = [s for s in (shutil.which("dash"), shutil.which("bash")) if s]
    extra = os.environ.get("RUNME_TEST_TOOLS", "").split(os.pathsep)  # folders with more shells and awks
    look = lambda name: shutil.which(name) or next((f"{d}/{name}" for d in extra if os.access(f"{d}/{name}", os.X_OK)), None)
    awks = list(dict.fromkeys(filter(None, (os.path.realpath(p) for p in map(look, ("awk", "mawk", "gawk", "original-awk")) if p))))
    pairs = [(found[0], a) for a in awks] + [(s, awks[0]) for s in found[1:]]
    busybox = look("busybox")
    if busybox:
        pairs.append((f"{busybox} sh", f"{busybox} awk"))
    return pairs


def main():
    part = sys.argv[1] if len(sys.argv) > 1 else ""
    prefix = "windows_" if WINDOWS else "case_"
    cases = [(n, f) for n, f in globals().items() if n.startswith(prefix) and callable(f) and part in n and n != "windows_box"]
    pairs = [("sh", "awk")] if WINDOWS else shells()
    begin, bad = time.time(), 0
    print("with", ", ".join(f"{s} + {Path(a.split()[0]).name}" for s, a in pairs))
    with tempfile.TemporaryDirectory(prefix="runme-", ignore_cleanup_errors=True) as top, \
            concurrent.futures.ThreadPoolExecutor(2 if WINDOWS else 8) as pool:
        def one(number, job):
            (name, function), (shell, awk) = job
            folder = Path(top).resolve() / str(number)
            folder.mkdir()
            try:
                function(Box(folder, shell, awk))
            except Exception as error:  # an assertion, or a command that failed
                return f"FAIL {name} [{shell}, {awk}]: {type(error).__name__}: {error}"
        jobs = [(c, p) for c in cases for p in pairs]
        for told in pool.map(one, range(len(jobs)), jobs):
            if told:
                bad += 1
                print(told)
    for s in sorted(skipped):
        print("not run:", s)
    print(f"{len(jobs) - bad} of {len(jobs)} runs passed: {len(cases)} cases, {time.time() - begin:.0f} s")
    return 1 if bad or not jobs else 0


if __name__ == "__main__":
    sys.exit(main())
