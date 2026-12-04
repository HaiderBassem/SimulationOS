# Contributing to SimulationOS

Thank you for helping. SimulationOS is an archiso profile: every change is a
change to files in this repository, and every change is checked by the same
pipeline before it reaches a release.

## Ways to help

| You want to... | Go to |
|---|---|
| Report something broken | [Bug report](../../issues/new?template=bug_report.yml) |
| Tell us it works (or not) on your hardware | [Hardware report](../../issues/new?template=hardware_report.yml) |
| Suggest a feature | [Feature request](../../issues/new?template=feature_request.yml) |
| Ask a question, share a setup | [Discussions](../../discussions) |
| Report a security problem | [SECURITY.md](SECURITY.md), privately |
| Write code or docs | read on |

New here? Issues labelled
[`good first issue`](../../issues?q=is%3Aopen+label%3A%22good+first+issue%22)
are small and well described.

## The repository in one minute

```
packages.x86_64          everything installed into the ISO
airootfs/                files copied over the root filesystem
  etc/skel/.config/      the desktop every new user gets (Hyprland, Waybar, ...)
  usr/local/bin/simos-*  the desktop's commands (one concern each)
  usr/share/simulationos/calamares/   the installer
scripts/                 validation, build, tests
docs/architecture.md     why things are the way they are
docs/adr/                one record per significant decision
```

[`docs/building.md`](docs/building.md) explains the build, the tests and the
release process. Read [`docs/architecture.md`](docs/architecture.md) before a large change, and
add an ADR in [`docs/adr/`](docs/adr) when you make a decision someone could
reasonably have made differently.

## Workflow

1. **Open or pick an issue** for anything bigger than a typo, so the approach
   can be agreed before you spend time on it.
2. **Branch** from `main`: `feat/…`, `fix/…`, `docs/…`, `ci/…`, `chore/…`.
3. **Validate** locally. It takes seconds and needs no Arch host:
   ```bash
   ./scripts/validate-profile.sh
   ```
4. **Try it.** On SimulationOS itself, desktop changes can be applied to your
   running system: `sudo ./scripts/apply-to-system.sh && ./scripts/apply-to-system.sh --user`.
   For installer or boot changes, build and boot the ISO:
   `./build.sh && ./scripts/test-iso.sh`.
5. **Open a pull request.** The template asks what you changed, why, and how
   you tested it. CI then validates, builds the ISO, boots it (UEFI and BIOS)
   and installs it to a disk; all of it must pass.
6. **Merge.** Pull requests are squash-merged; the PR title becomes the
   commit message, so make it a good one.

## Commit and PR titles

[Conventional Commits](https://www.conventionalcommits.org):

```
feat: battery charge limit in the welcome
fix(installer): keep the keyboard layout on the installed system
docs: explain the NVIDIA fallback
```

Types: `feat`, `fix`, `docs`, `ci`, `test`, `refactor`, `perf`, `chore`.
Release notes are generated from merged PRs and grouped by label.

## Rules the validator enforces (and why)

- **Every command the desktop starts must be shipped**: a package in
  `packages.x86_64` or a script in `airootfs/usr/local/bin`.
- **Scripts need a `file_permissions` entry** in `profiledef.sh`; mkarchiso
  does not keep file modes.
- **No personal paths or hardware**: no `/home/<you>`, no specific touchpad,
  monitor or audio device. Personal settings belong in `~/.config/hypr/user.lua`.
- **One tool per job**: one terminal, one launcher, one clipboard manager, one
  bar icon per function. Do not add a second way to do something that already
  has one.
- **One name**: SimulationOS, with no release-stage suffix, on every surface.

## Style

- Shell: `bash`, `set -u` (or `-euo pipefail`), clean under
  `shellcheck -S warning`. Comments explain *why*, not *what*.
- Docs: user-facing changes update [`docs/using.md`](docs/using.md) or
  [`docs/install.md`](docs/install.md). `scripts/check-doc-links.py` (run in
  CI) fails on broken links.
- User-facing text: short, plain, no jargon. The desktop speaks to people who
  are not Linux experts.
- Colours come from the palette in `simos-theme` (`classic`); do not hardcode
  new ones.

## Licence

By contributing you agree that your contribution is licensed under the
[GPL-3.0](LICENSE), like the rest of the project.
