"""The verbs simos-admin may run as root, and the validation of their arguments.

This module decides; /usr/local/bin/simos-admin executes. Keeping the
decision pure (argv in, a plan of argv lists out) is what makes the boundary
testable without root: tests/test_admin.py feeds it hostile input.

Rules (docs/core.md, "Privilege"):
- a verb is on the allow-list or it is refused;
- every argument matches a pattern or an enumerated set, checked here;
- the plan is a list of argv lists, run without a shell, with absolute paths;
- a verb only does what its polkit message says (org.simulationos.admin.policy).
"""
import re
import subprocess
from dataclasses import dataclass, field
from typing import Callable, List

# A systemd unit name: systemd.unit(5) allows ASCII letters, digits, ":-_.\"
# and "@" for instances. Backslash (escaping) and anything starting with "-"
# (an option) are refused on purpose; the type suffix is limited to the types
# that can sensibly be restarted.
UNIT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9:_.@-]{0,200}\.(service|socket|timer|path|mount)$")

SYSTEMCTL = "/usr/bin/systemctl"
TIMEDATECTL = "/usr/bin/timedatectl"
PACCACHE = "/usr/bin/paccache"
WIFI_COUNTRY = "/usr/lib/simulationos/wifi-country"

KEEP_MIN, KEEP_MAX = 1, 5          # package versions paccache keeps


class Refused(Exception):
    """The request is not allowed; the message is safe to show and to log."""


@dataclass
class Plan:
    verb: str
    args: List[str]
    commands: List[List[str]] = field(default_factory=list)
    summary: str = ""


def _is_failed(unit, run):
    r = run([SYSTEMCTL, "is-failed", "--quiet", "--", unit], capture_output=True, timeout=10)
    return r.returncode == 0


def restart_unit(args, run):
    if len(args) != 1:
        raise Refused("restart-unit takes one unit name")
    unit = args[0]
    if not UNIT.match(unit):
        raise Refused("not a valid unit name")
    # Only a unit that has failed: this verb repairs, it is not a general
    # "restart anything" (restarting the display manager would end the session).
    if not _is_failed(unit, run):
        raise Refused(f"{unit} has not failed; only failed services are restarted")
    return Plan("restart-unit", [unit], [[SYSTEMCTL, "restart", "--", unit]],
                f"restart the failed system service {unit}")


def clean_package_cache(args, run):
    if len(args) != 1 or not re.fullmatch(r"[0-9]", args[0]):
        raise Refused(f"clean-package-cache takes how many versions to keep, {KEEP_MIN}-{KEEP_MAX}")
    keep = int(args[0])
    if not KEEP_MIN <= keep <= KEEP_MAX:
        raise Refused(f"keep between {KEEP_MIN} and {KEEP_MAX} versions")
    return Plan("clean-package-cache", [str(keep)], [[PACCACHE, "-r", "-k", str(keep)]],
                f"remove cached package downloads, keeping the newest {keep}")


def enable_trim(args, run):
    if args:
        raise Refused("enable-trim takes no arguments")
    return Plan("enable-trim", [], [[SYSTEMCTL, "enable", "--now", "fstrim.timer"]],
                "trim SSDs once a week (fstrim.timer)")


def enable_time_sync(args, run):
    if args:
        raise Refused("enable-time-sync takes no arguments")
    return Plan("enable-time-sync", [], [[TIMEDATECTL, "set-ntp", "true"]],
                "keep the clock synchronised over the network")


def wifi_country(args, run):
    # The helper checks the code again, against wireless-regdb's own list.
    if len(args) != 1 or not re.fullmatch(r"00|[A-Z]{2}", args[0]):
        raise Refused("wifi-country takes a country code: two capital letters, or 00")
    return Plan("wifi-country", [args[0]], [[WIFI_COUNTRY, args[0]]],
                f"set the Wi-Fi country to {args[0]}")


# verb -> (planner, polkit action id). The action ids must match
# /usr/share/polkit-1/actions/org.simulationos.admin.policy (checked by tests).
SNAPSHOT_RESTORE = "/usr/lib/simulationos/snapshot-restore"
SNAPSHOT_NUMBER = re.compile(r"^[1-9][0-9]{0,5}$")


def snapshot_restore(args, run):
    if len(args) != 1 or not SNAPSHOT_NUMBER.match(args[0]):
        raise Refused("snapshot-restore takes one snapshot number")
    # The helper checks the rest (the layout, that N exists and is a
    # system) as root, where it can see the top of the disk.
    return Plan("snapshot-restore", [args[0]], [[SNAPSHOT_RESTORE, args[0]]],
                f"make snapshot {args[0]} the system from the next restart")


VERBS = {
    "restart-unit": (restart_unit, "org.simulationos.admin.restart-unit"),
    "clean-package-cache": (clean_package_cache, "org.simulationos.admin.clean-package-cache"),
    "enable-trim": (enable_trim, "org.simulationos.admin.enable-trim"),
    "enable-time-sync": (enable_time_sync, "org.simulationos.admin.enable-time-sync"),
    "wifi-country": (wifi_country, "org.simulationos.admin.wifi-country"),
    "snapshot-restore": (snapshot_restore, "org.simulationos.admin.snapshot-restore"),
}


def plan(argv, run: Callable = subprocess.run) -> Plan:
    """argv without the program name -> Plan, or raise Refused."""
    if not argv:
        raise Refused("no verb given")
    verb, args = argv[0], list(argv[1:])
    if verb not in VERBS:
        raise Refused("unknown verb")
    for a in args:
        if not isinstance(a, str) or len(a) > 256 or any(c in a for c in "\0\n\r"):
            raise Refused("invalid argument")
    return VERBS[verb][0](args, run)


def command(verb, *args):
    """The argv a desktop program uses to ask for a verb (through polkit)."""
    return ["pkexec", "/usr/local/bin/simos-admin", verb, *args]
