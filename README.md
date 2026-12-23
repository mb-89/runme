# RUNME

One file that starts any small tool on a machine that has only its package manager. Copy it into the tool, and say in
the tool's `se.yaml` what to do:

```yaml
runme:
  need: git uv
  run: uv run --project $here obs-document
```

Then `./RUNME.cmd --help` (Linux, macOS) or `.\RUNME.cmd --help` (Windows) installs what is missing and starts the tool
with your words. The head of [RUNME.cmd](RUNME.cmd) has the whole format, and [DESIGN.md](DESIGN.md) the reasons.

To take RUNME into a project: copy `RUNME.cmd`, keep it executable, write the section, and add this line to
`.gitattributes`: `/RUNME.cmd text eol=lf`. To take a new version, copy the file again. The section works without SE. On
a machine with SE, read "SE" in [DESIGN.md](DESIGN.md) first.

A program (a service, a hook, Python) starts it as `sh RUNME.cmd`: the file has no `#!` line, because cmd reads it too.
Use `sh RUNME.cmd` in Git's bash on Windows as well: that bash loses the quotes when it starts a `.cmd` file itself.

RUNME runs the commands of the project it is in. Read the section before the first start, as you would read a Makefile.

`RUNME.cmd install` installs the tool and does not start it. `RUNME.cmd update` takes its new version, and with
`--dry-run` it only says what that is. Every other word goes to the tool.

`./RUNME.cmd` in this repository runs the tests. A release is a tag `v<number>`, equal to the line `_version=` in the file.
