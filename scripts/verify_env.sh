#!/usr/bin/env bash
# Qubro RT-Sentinel - host environment sanity check.
#   source ~/qnx800/qnxsdp-env.sh && ./scripts/verify_env.sh [TARGET_IP] [PORT]
# TARGET_IP/PORT are optional; if given, tests TCP reachability of the agent.
set -u
ok()   { printf '  [ OK ] %s\n' "$*"; }
bad()  { printf '  [FAIL] %s\n' "$*"; FAIL=1; }
FAIL=0

echo "== QNX SDP environment =="
[ -n "${QNX_HOST:-}" ]   && ok "QNX_HOST=$QNX_HOST"     || bad "QNX_HOST unset (source qnxsdp-env.sh)"
[ -n "${QNX_TARGET:-}" ] && ok "QNX_TARGET=$QNX_TARGET" || bad "QNX_TARGET unset"
if command -v qcc >/dev/null; then
  ok "qcc at $(command -v qcc)"
  qcc -V 2>&1 | grep -Ei 'gcc_ntox86_64|gcc_ntoaarch64le' | sed 's/^/         /' \
    || bad "no x86_64/aarch64le variant listed by 'qcc -V'"
else
  bad "qcc not in PATH"
fi

echo "== KVM / QEMU =="
[ -r /dev/kvm ] && [ -w /dev/kvm ] && ok "/dev/kvm accessible" \
  || bad "/dev/kvm not accessible (check 'groups' for kvm, BIOS virtualization)"
for q in qemu-system-x86_64 qemu-system-aarch64; do
  command -v "$q" >/dev/null && ok "$q $($q --version | head -1)" || echo "  [skip] $q not installed"
done
command -v mkqnximage >/dev/null && ok "mkqnximage found" || bad "mkqnximage not in PATH"

echo "== Toolchain smoke test =="
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
printf '#include <stdio.h>\n#include <sys/neutrino.h>\nint main(void){printf("%%llu\\n",(unsigned long long)ClockCycles());return 0;}\n' > "$tmp/t.c"
if qcc -Vgcc_ntox86_64 "$tmp/t.c" -o "$tmp/t" 2>"$tmp/err"; then ok "qcc built a QNX x86_64 binary"; file "$tmp/t" | sed 's/^/         /'
else bad "qcc compile failed:"; sed 's/^/         /' "$tmp/err"; fi

if [ $# -ge 1 ]; then
  ip=$1; port=${2:-9090}
  echo "== Target reachability ($ip:$port) =="
  ping -c1 -W2 "$ip" >/dev/null 2>&1 && ok "ping $ip" || bad "no ping reply from $ip"
  (exec 3<>"/dev/tcp/$ip/$port") 2>/dev/null && ok "TCP $port open (agent listening)" \
    || bad "TCP $port closed (agent not running or port not forwarded)"
fi

exit $FAIL
