# Security policy

## Supported versions

SimulationOS is a rolling distribution. Security fixes go into `main` and the
next release; installed systems receive package fixes through `simos-update`
(Arch Linux and CachyOS repositories).

| Version | Supported |
|---|---|
| Latest release | yes |
| Older releases | update with `simos-update`, or install the latest ISO |

## Reporting a vulnerability

**Please do not open a public issue.** Report privately through
[GitHub's private vulnerability reporting](../../security/advisories/new)
("Report a vulnerability" on the Security tab).

Include what is affected (ISO, installer, a `simos-*` command, a default
configuration), how to reproduce it, and the impact you expect.

You can expect an acknowledgement within 3 days and an assessment within 7.
Fixes are released as soon as they are verified, with credit to you unless you
prefer otherwise.

## Verifying what you download

Every release is built and tested by this repository's GitHub Actions
pipeline and ships with `SHA256SUMS`, a software bill of materials (SPDX 2.3)
and signed attestations (Sigstore, via GitHub):

```bash
gh attestation verify simulationos-<version>-x86_64.iso -R HaiderBassem/SimulationOS
```

A file that fails this check was not produced by SimulationOS's pipeline;
please report where you got it.

## In scope

- SimulationOS's own code and configuration in this repository: the
  `simos-*` commands, installer configuration, `simulationos-deloop`, default
  permissions, sudo/polkit rules, services enabled by default.
- The live medium leaking into the installed system (autologin, passwordless
  sudo or root, permissive polkit).

## The root boundary

The desktop runs as you. The one way it acts as root is `simos-admin`,
through polkit: an allow-list of verbs, each with its own polkit action and
password dialog, every argument validated before anything runs, no shell,
every call in the journal (`journalctl -t simos-admin`). Details and the
list of verbs: [docs/core.md](docs/core.md#privilege-simos-admin). A way to
make `simos-admin` do anything its verb does not describe is a vulnerability;
please report it as above.

## Out of scope

Vulnerabilities in upstream packages (the kernel, Hyprland, Firefox, ...)
belong to their projects or to Arch Linux / CachyOS. If SimulationOS ships or
configures them in a way that makes them worse, that *is* in scope.
