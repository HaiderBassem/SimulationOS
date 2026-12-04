# ADR 0017 - fish is the default shell

**Status:** accepted · 2026-12-05

## Context
The interactive shell is where a developer spends the day. bash needs a large
amount of configuration to offer autosuggestions, syntax highlighting and good
completion; fish has them built in.

## Decision
fish is the login shell of the live user, of every account the installer
creates (`users.conf`), and of accounts made later with `useradd`
(`/etc/default/useradd`). One system-wide file,
`/etc/fish/conf.d/simulationos.fish`, holds the colours, aliases,
abbreviations, functions and tool integrations; users override it in
`~/.config/fish/config.fish`. root keeps bash. bash stays installed.

Tool integrations (starship, zoxide, fzf, atuin, direnv, mise) are generated
once into `~/.cache/fish-init` and regenerated only when the tool's binary is
newer than its cache, which takes a new shell from ~400 ms to ~40 ms.

## Consequences
fish is not POSIX: `/bin/sh` scripts are unaffected, but the install test
switches its serial session to bash before it runs commands, and
`/etc/profile.d` is honoured at login because SDDM sources it for fish users.
