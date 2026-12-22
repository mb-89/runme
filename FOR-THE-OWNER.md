# RUNME: what you get, and what you decide

**It works on Linux: one file starts all your tools. The first version also ran on real Windows and showed one fault, which
is repaired but not tried there again. macOS is open. Do not roll it out before the tests on GitHub are green.**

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

The first version, without the repairs of the reviews, ran on GitHub. Ubuntu, Debian and Fedora were green, with real
installs of Git, Go, Node and uv. On Windows a real install of uv worked and every word arrived. Open are:

- **Windows.** RUNME always reported success, also when the tool failed. This is repaired and works in Wine, a Windows
  imitation. The real Windows has not run the repaired version.
- **macOS.** The first run did not end after 10 minutes. I think the test program hung, not RUNME, and changed it. I could
  not try it. brew was only a stand-in.

## Your decisions

1. **The first release?** `mb-89/runme` is public and holds the first version, without the repairs. Proposal: put the
   repaired version there, and give it the tag `v1` when all three systems are green. RUNME looks for that tag.
2. **`se.yaml` in tools that are not SE projects?** Today SE takes every repository with a `se.yaml` as its project, and
   it tells people to remove the section. Proposal: keep `se.yaml` everywhere and change SE first: it accepts the section,
   and a `se.yaml` with only `runme:` is no SE project. The other way is a file `runme.yaml`: no change in SE, one name more.
3. **The name of the section and the file?** Proposal: `runme:` and `RUNME.cmd`. Linux and macOS people type `./RUNME.cmd`
   too, because Windows needs that ending.
4. **The open build MOD1.11** (https://github.com/mb-89/SE/pull/2874)? Its check is green, but it adds 904 lines to SE and
   keeps a start script only for SE. Proposal: do not merge it now. Put RUNME into SE first, then cut from MOD1.11 what
   RUNME does already, and look at the rest again.
