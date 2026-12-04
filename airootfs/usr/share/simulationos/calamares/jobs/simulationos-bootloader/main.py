# SPDX-License-Identifier: GPL-3.0-or-later
"""Record GRUB as the boot loader for cachyos-calamares' grubcfg (see module.desc)."""
import libcalamares


def pretty_name():
    return "Choosing the boot loader"


def run():
    libcalamares.globalstorage.insert("packagechooser_bootloader", "grub")
    libcalamares.utils.debug("simulationos-bootloader: packagechooser_bootloader = grub")
    return None
