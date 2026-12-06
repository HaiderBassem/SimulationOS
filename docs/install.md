# Installing SimulationOS

This guide takes you from download to your first login. It assumes no Linux
experience. Installing takes about 10 minutes once the USB stick is ready.

- [What you need](#what-you-need)
- [1. Download](#1-download)
- [2. Check the download](#2-check-the-download)
- [3. Make a bootable USB stick](#3-make-a-bootable-usb-stick)
- [4. Boot from the USB stick](#4-boot-from-the-usb-stick)
- [5. Try it, then install](#5-try-it-then-install)
- [6. First login](#6-first-login)
- [Keeping Windows (dual boot)](#keeping-windows-dual-boot)
- [Installing in a virtual machine](#installing-in-a-virtual-machine)
- [If something goes wrong](#if-something-goes-wrong)

## What you need

| | Minimum | Recommended |
|---|---|---|
| Processor | 64-bit (x86_64) Intel or AMD | any from the last 10 years |
| Memory | 2 GB | 8 GB or more |
| Disk | 15 GB | 50 GB or more, SSD |
| Graphics | anything with a Linux driver | Intel, AMD, or NVIDIA GTX 16 / RTX and newer |
| USB stick | 8 GB (it will be erased) | |
| Internet | not needed to install | for updates and extra apps |

**Back up your files first.** Installing can erase the disk you choose.

## 1. Download

Open the [latest release](https://github.com/HaiderBassem/SimulationOS/releases/latest)
and download, under **Assets**:

- the ISO: `simulationos-<date>-x86_64.iso`. Large ISOs are published in parts
  (`.iso.part0`, `.iso.part1`, ...); download **all** of them.
- `SHA256SUMS`

Put everything in the same folder.

If the ISO came in parts, join them into a file with the ISO's own name (the
release notes show the exact command). Keep that name: `SHA256SUMS` lists the
ISO under it, so a file named anything else is skipped by the check below.

| On | Run in that folder (with the release's date) |
|---|---|
| Linux / macOS | `cat simulationos-<date>-x86_64.iso.part* > simulationos-<date>-x86_64.iso` |
| Windows (PowerShell) | `cmd /c copy /b simulationos-<date>-x86_64.iso.part0+simulationos-<date>-x86_64.iso.part1 simulationos-<date>-x86_64.iso` (every part, in order) |

## 2. Check the download

This proves the file is complete and is exactly what this project published.

| On | Run in the download folder | Expected |
|---|---|---|
| Linux | `sha256sum -c SHA256SUMS --ignore-missing` | `simulationos-<date>-x86_64.iso: OK` (the `.part` lines may also say OK; the `.iso` line is the one that counts) |
| macOS | `shasum -a 256 -c SHA256SUMS --ignore-missing` | the same |
| Windows (PowerShell) | `Get-FileHash .\simulationos-<date>-x86_64.iso` | the same hash as the `.iso` line in `SHA256SUMS` |

Every release is built by this repository's CI. With the
[GitHub CLI](https://cli.github.com) you can also verify where the file came from:

```bash
gh attestation verify simulationos-*.iso -R HaiderBassem/SimulationOS
```

## 3. Make a bootable USB stick

This erases the USB stick.

- **Windows, macOS, Linux:** [balenaEtcher](https://etcher.balena.io) or
  [Fedora Media Writer](https://github.com/FedoraQt/MediaWriter/releases):
  choose the ISO, choose the stick, write.
- **Windows:** [Rufus](https://rufus.ie) works too; when asked, choose
  **DD image mode**.
- **[Ventoy](https://www.ventoy.net):** copy the ISO onto a Ventoy stick.
- **Linux terminal:** find the stick with `lsblk` (for example `/dev/sdb`, not
  a partition like `/dev/sdb1`), then:
  ```bash
  sudo dd if=simulationos.iso of=/dev/sdX bs=4M status=progress oflag=sync
  ```

## 4. Boot from the USB stick

1. Plug in the stick and restart the computer.
2. While it starts, press the **boot menu key** and choose the USB stick
   (often listed as "UEFI: <stick name>").

   | Computer | Boot menu key |
   |---|---|
   | Acer, Asus (most), Dell, Lenovo laptops, MSI | **F12** or **F11** |
   | HP | **F9** (or Esc, then F9) |
   | Lenovo (some) | **F12**, or the small Novo button |
   | Asus desktops | **F8** |
   | Mac (Intel) | hold **Option** (⌥) |

3. **Secure Boot must be off.** If the computer refuses to start the stick,
   open the firmware settings (usually **F2** or **Del** at start-up), turn
   **Secure Boot** off, save and restart.

The SimulationOS boot menu appears. Press Enter, or wait a few seconds. (The
*with speech* entry starts a screen reader for blind and low-vision users.)

## 5. Try it, then install

The USB stick starts a complete SimulationOS desktop. Nothing is changed on
your computer until you install. Try it: Wi-Fi is the network icon in the top
bar, **Super+Return** opens a terminal, **Super+D** opens apps.

When you are ready, click **Install SimulationOS** in the top bar. The
installer asks, in order:

1. **Language**
2. **Location** (time zone): click your city.
3. **Keyboard:** your layout. You can add more languages later.
4. **Partitions:** where to install.
   - **Erase disk:** use the whole disk for SimulationOS. Everything on it is
     deleted.
     - **Encrypt system** (optional): the whole system and your files are
       encrypted with a passphrase you choose. You type it once, when the
       computer starts, before the boot menu; unlocking takes several
       seconds. Without the passphrase nobody can read the disk, **you
       included**: there is no way to recover it, so keep it somewhere safe.
       The passphrase is read with an **English (US) keyboard layout** at
       that point, whatever layout you choose: use letters, digits and
       symbols you can type on a US layout.
   - **Install alongside:** keep Windows (or another system) and give
     SimulationOS part of the disk. See [dual boot](#keeping-windows-dual-boot).
   - **Manual partitioning:** for experts.
5. **Users:** your name, a user name, the computer's name and a password.
   This password is also the one for administration (`sudo`).
6. **Summary:** check it, then **Install**.

When it says *All done*, restart and remove the USB stick when asked.

## 6. First login

Log in with your password. A short welcome offers, one step at a time:
wallpaper, colour theme, keyboard languages, prayer times, battery charge
limit (laptops), the NVIDIA driver (if needed), games, programming tools and
updates. **Esc** skips a step; everything can be changed later from
**Super+A → Welcome & setup**.

Next: [Using SimulationOS](using.md): the shortcuts, menus and everyday tasks.

## Keeping Windows (dual boot)

1. **In Windows first:**
   - Turn off **Fast Startup**: Control Panel → Power Options → *Choose what
     the power buttons do* → *Change settings that are currently unavailable*
     → untick *Turn on fast startup*.
   - If the disk is encrypted with **BitLocker**, write down the recovery key
     (aka.ms/myrecoverykey) or turn BitLocker off. Changing partitions can
     make Windows ask for it.
2. In the installer choose **Install alongside** and drag the divider to give
   SimulationOS at least 30 GB.
3. After installation the boot menu lists **SimulationOS Linux** and **Windows Boot
   Manager**. SimulationOS starts after 3 seconds; use the arrow keys to pick
   Windows.

## Installing in a virtual machine

Hyprland needs a 3D-capable virtual graphics card, otherwise the screen stays
black after boot.

- **virt-manager / QEMU:** video **Virtio** with 3D acceleration (OpenGL) on.
- **VirtualBox:** Display → Graphics Controller **VMSVGA**, *Enable 3D
  Acceleration* on, video memory 128 MB. Enable EFI under System.
- **VMware:** *Accelerate 3D graphics* on.

Give the VM at least 4 GB of memory and 2 processors.

## If something goes wrong

| Problem | What to do |
|---|---|
| The computer does not start from the stick | Use the boot menu key, turn Secure Boot off, try another USB port, re-write the stick. |
| Black screen after the boot menu | Wait a minute: the first start of the desktop can be slow from a USB stick. In a VM, enable 3D (above). Still black? Press Ctrl+Alt+F2 to see whether the system is running, and [send a hardware report](https://github.com/HaiderBassem/SimulationOS/issues/new?template=hardware_report.yml) with your graphics card. |
| No Wi-Fi in the live session | Click the network icon in the bar. Some Broadcom and very new Realtek cards need a cable or phone tethering first. |
| The installer refuses to continue | It lists what is missing: 15 GB of disk, 2 GB of memory, or a power cable on laptops (recommended). |
| Windows is missing from the boot menu | Start SimulationOS and run `sudo grub-mkconfig -o /boot/grub/grub.cfg`. |
| Anything else | Run `simos-doctor` in a terminal: it checks the whole system and says how to fix what it finds. Still stuck? [Ask in Discussions](https://github.com/HaiderBassem/SimulationOS/discussions) or [open a bug report](https://github.com/HaiderBassem/SimulationOS/issues/new?template=bug_report.yml). |
