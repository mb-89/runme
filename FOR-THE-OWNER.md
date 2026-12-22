# RUNME: what you get, and what you decide

**It works on Linux: one file starts all your tools. Windows and macOS are not tried yet. Do not roll it out before the
first test run on GitHub is green.**

## What it is

`RUNME.cmd` is one file, the same in every tool. It looks into the `se.yaml` next to it, finds its section, installs
what is missing, and starts the tool with your words. For obs, the section is:

```yaml
runme:
  need: git uv npm
  run: uv run --project $here obs-document
```

A third line, `prepare:`, is there for tools that must be built first. That is the whole format.

Once a day it looks in the background if the tool or RUNME has something new. The next start tells you. `RUNME.cmd
--runme update` takes the new version of the tool, and goes back if that version does not work. Nothing changes by itself.

## What each tool gets

I tried each one on a copy. Your repositories are unchanged.

| Tool | Gets | Loses |
|---|---|---|
| obs | the file, 3 lines | `RUNME.sh`, `RUNME.ps1`, `RUNME.conf` (115 lines) |
| obs-html | the file, 4 lines | nothing, it had no start script |
| se-flow | the file, 4 lines, and a small repair in `build.js`: two starts at once could break each other | nothing |
| SE | the file, 4 lines | see below |
| a new tool | the file, 3 lines | |

## What SE can delete

- **Now, about 450 lines:** its own `RUNME.cmd` (97) and most of its two test files for it (about 355).
- **Later, about 325 lines:** the part of its installer that brings Git. This is a rough count, not tried.
- **Stays in SE:** everything that puts SE into the agents (install, repair, remove).

## What is not proven

- **Windows.** The first 25 lines are for Windows only. They ran only in Wine, a Windows imitation, with a stand-in for Git.
- **macOS.** I tested its old shell, not the system.
- **Real installs.** Only uv came through its real installer. apt, dnf, brew and winget were stand-ins.
- The test file for GitHub covers all of this except brew. It has never run.

## Your decisions

1. **A repository of its own?** `mb-89/runme` exists and is empty. Proposal: yes, put this there and let the tests run on
   Windows and macOS. RUNME looks there for its own new versions, so the repository must be public.
2. **`se.yaml` in tools that are not SE projects?** Today SE takes every repository with a `se.yaml` as its project, and
   it tells people to remove the section. Proposal: keep `se.yaml` everywhere and change SE first: it accepts the section,
   and a `se.yaml` with only `runme:` is no SE project. The other way is a file `runme.yaml`: no change in SE, one name more.
3. **The name of the section and the file?** Proposal: `runme:` and `RUNME.cmd`. Linux and macOS people type `./RUNME.cmd`
   too, because Windows needs that ending.
4. **The open build MOD1.11** (https://github.com/mb-89/SE/pull/2874)? Its check is green, but it adds 904 lines to SE and
   keeps a start script only for SE. Proposal: do not merge it now. Put RUNME into SE first, then cut from MOD1.11 what
   RUNME does already, and look at the rest again.
