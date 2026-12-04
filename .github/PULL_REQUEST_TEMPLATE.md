## What and why

<!-- What does this change, and what problem does it solve? Link the issue: Closes #123 -->

## How it was tested

<!-- Tick what you did. CI also builds, boots and installs the ISO. -->

- [ ] `./scripts/validate-profile.sh` passes
- [ ] Tried on a running SimulationOS (`apply-to-system.sh`)
- [ ] Built and booted the ISO (`./build.sh && ./scripts/test-iso.sh`)
- [ ] Installed to a disk (`./scripts/test-iso.sh --install`)

## Checklist

- [ ] One tool per job: this does not add a second way to do something
- [ ] No personal paths, hardware names or credentials
- [ ] New scripts are in `profiledef.sh` `file_permissions`
- [ ] User-visible change: README / docs updated
- [ ] Significant decision: ADR added in `docs/adr/`
