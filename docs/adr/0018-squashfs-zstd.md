# ADR 0018 - zstd for the live image

**Status:** accepted · 2026-12-05

## Context
The live root is a SquashFS read on demand. xz gives the smallest ISO but is
the slowest to decompress, which is what the live session and the installer's
`unpackfs` wait on.

## Decision
`-comp zstd -Xcompression-level 19 -b 1M`.

## Consequences
Several times faster decompression for an image roughly 10% larger than xz.
Build time is similar at level 19.
