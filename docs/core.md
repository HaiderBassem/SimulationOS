# Simulation Core

The shared base of the SimulationOS desktop: a Python package that reads
the machine's state, and the `simos` command that is its stable contract.
Why it is built this way: [ADR 0022](adr/0022-simulation-core.md).

```
/usr/lib/simulationos/simos/   the package
    system.py                  CPU, memory + pressure, disks, power, temperature, GPUs, traffic, apps
    diagnose.py                health checks → findings with evidence
/usr/local/bin/simos           the command
/usr/local/bin/simos-center    the command center (first client)
tests/                         unit tests (python3 -m unittest, in tests/)
```

## Rules for every module

1. **Read, never change.** A module returns dataclasses. Changing the
   system is done by commands, with the user's consent, through argv lists
   (never a shell string). Root goes through `simos-admin` (#26) only.
2. **Never wake hardware to measure it.** A runtime-suspended GPU is
   reported as asleep. Anything with a cost (a subprocess, a disk walk) is
   skipped by `Sampler.sample(slow=False)`.
3. **Testable.** Every reader takes `root` (default `/`) so tests run on a
   generated tree; subprocess calls take an injectable `run`.
4. **Plain words, honest confidence.** Findings say what was observed;
   a cause is `verified` only when the evidence shows it directly.

## The command

```
simos system [--json] [--no-apps]
simos health [--json]
simos version [--json]
```

| Exit status | Meaning |
|---|---|
| 0 | ok |
| 1 | a problem was found (`health`) |
| 2 | usage error |
| 3 | not available on this machine |

Text output is for people and may change. **JSON output is the contract:**
fields are only ever added. If one ever has to be removed or renamed, `API`
in `simos/__init__.py` goes up and `simos version --json` reports it.

### `simos system --json`

| Field | Type | Meaning |
|---|---|---|
| `time` | number | Unix time of the reading |
| `uptime` | number | seconds since boot |
| `cpu.model`, `cpu.cores` | string, int | processor name, hardware threads |
| `cpu.percent` | number | busy share of all cores since the previous reading, 0-100 |
| `cpu.per_core` | number[] | the same per core |
| `cpu.frequency_mhz` | number | average current frequency |
| `cpu.load` | number[3] | load average 1/5/15 min |
| `cpu.pressure`, `memory.pressure`, `io_pressure` | Pressure | see below |
| `memory.total`, `.available`, `.used`, `.cached` | bytes | `used` = total − available: what apps really hold |
| `memory.used_percent` | number | |
| `memory.swap_total`, `.swap_used` | bytes | |
| `memory.zram` | bool | swap is compressed memory, not disk |
| `temperatures[]` | `{label, celsius, high, critical}` | the CPU package first |
| `disks[]` | `{mount, device, fstype, total, free, used_percent}` | real filesystems, one per device; `free` is what you can use |
| `power.on_ac` | bool or null | null: no mains supply reported |
| `power.batteries[]` | `{name, percent, status, health, watts, hours_left}` | `health`: full charge now vs. design, % |
| `power.profile` | string or null | power-profiles-daemon profile |
| `gpus[]` | `{card, vendor, driver, awake, percent, memory_used, memory_total, celsius}` | values null when they could not be read without waking the GPU |
| `network` | `{iface: {rx, tx}}` | bytes per second, loopback excluded |
| `apps[]` | `{name, pid, pids, memory, percent, command, kind}` | see below |

**Pressure** (`{resource, some10, some60, some300, full10, full60, full300,
available}`): the share of the last 10/60/300 seconds in which at least one
task (`some`) or every task (`full`) waited for the resource, in percent,
from the kernel's PSI ([docs](https://docs.kernel.org/accounting/psi.html)).
It answers "is the machine coping?" better than "how much is used".

**Apps** are what a person thinks of as one program: the process they
started and everything it started (a browser's tabs, a terminal's shell),
your processes only. `kind` is `app`, `desktop` (the compositor, bar, panel
and SimulationOS helpers, as one entry) or `service` (your systemd units:
sound, portals, D-Bus, as one entry). Only `app` entries may be offered for
ending. `memory` is private memory (RssAnon + RssShmem).

### `simos health --json`

```json
{"verdict": "ok|warning|problem", "summary": "one sentence",
 "findings": [Finding, ...]}
```

A **Finding**:

| Field | Meaning |
|---|---|
| `id` | stable identifier, e.g. `memory-pressure`, `disk-full:/` |
| `severity` | `info`, `warning` or `problem` |
| `title` | one plain sentence |
| `detail` | why it matters |
| `confidence` | `observed` (a fact, no cause claimed) · `likely` (a probable cause from indirect evidence) · `verified` (the evidence shows the cause) |
| `evidence[]` | what was read, and its value |
| `cause` | the probable or verified cause, or null |
| `actions[]` | `{label, command (argv), changes, needs_admin}` |

Checks and their thresholds are named constants at the top of
`diagnose.py`: memory and CPU pressure, disk stalls, disk space, CPU
temperature against the chip's own limit, battery wear, failed system and
user units.

## Adding a module

1. `simos/<area>.py`: dataclasses and functions taking `root` (and `run`
   for subprocesses); no side effects.
2. `tests/test_<area>.py` with generated inputs, including a machine that
   lacks the hardware or tool (it must report "not available", not crash).
3. A verb in `/usr/local/bin/simos` with `--json`, and its fields in this
   page.
4. If it needs root: a verb in `simos-admin` (#26), never `sudo` from code.

## Costs (reference laptop, 2026-12-05)

| Operation | Cost |
|---|---|
| `simos system` (one-shot, includes a 0.25 s sampling interval) | 0.66 s wall, 0.25 s CPU |
| One refresh in the command center (your ~90 processes) | 17.5 ms |
| Command center while hidden (on another workspace) | 0.10 % of one core |
| Python start + imports | ~25 ms |
