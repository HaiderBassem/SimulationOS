# ADR 0016 - NVIDIA: the open kernel driver on the medium, nouveau as fallback

**Status:** accepted · 2026-12-05

## Context
Until now NVIDIA GPUs fell back to `nouveau`. With Mesa 26 nouveau cannot
render on Turing and newer without NVK, so a modern GeForce sat unused, and on
hybrid laptops it also stayed powered on. CachyOS solves this with `chwd`,
which SimulationOS deliberately does not adopt (ADR 0003).

## Decision
- Ship `linux-cachyos-nvidia-open` (prebuilt for the shipped kernel),
  `nvidia-utils` and `nvidia-prime` on the ISO. No DKMS, no compiler.
- `simulationos-gpu-fallback.service` loads `nouveau` before the login
  screen for any NVIDIA display controller the open driver left unbound
  (Maxwell, Pascal, Volta and older).
- `simulationos-deloop` removes the NVIDIA packages from installs without an
  NVIDIA GPU.
- Hybrid laptops: desktop on the integrated GPU (`AQ_DRM_DEVICES`), NVIDIA in
  D3cold when idle, render offload on request (`simos-gpu run`).
- `nvidia-suspend/resume/hibernate` are enabled everywhere with a
  `ConditionPathExists=/proc/driver/nvidia/suspend` drop-in.

## Alternatives
- **`chwd`** — rejected: another distribution's hardware database and policy.
- **`nvidia-open-dkms`** — rejected for the medium: a compiler and headers at
  install time, and a module build on every kernel update. Still used by
  `setup-root nvidia` for kernels with no prebuilt module.
- **Proprietary `nvidia` (closed) modules** — dropped by NVIDIA for new GPUs;
  the 580 legacy branch for Maxwell–Volta is left to `nouveau`.

## Consequences
The ISO grows by ~1 GB uncompressed. A pre-Turing GeForce gets `nouveau`, as
before. The validator requires the module package to match the shipped kernel
and the suspend units to carry the condition.
