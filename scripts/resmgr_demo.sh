#!/bin/sh
# resmgr_demo.sh - run on the QNX GUEST as root. Shows /dev/sentinel end to end and
# saves the output to /tmp/resmgr_evidence.txt:
#   agent + resource manager start, two reads, agent ends (SIGTERM), read returns
#   "no frame", a new agent starts and the resource manager reconnects, resource
#   manager ends and /dev/sentinel disappears.
#
#   sh /tmp/resmgr_demo.sh        (needs /tmp/rt_sentinel_agent and /tmp/sentinel_resmgr)
OUT=${OUT:-/tmp/resmgr_evidence.txt}
AGENT=${AGENT:-/tmp/rt_sentinel_agent}
RESMGR=${RESMGR:-/tmp/sentinel_resmgr}

if pidin | grep -q -e rt_sentinel_agent -e sentinel_resmgr; then
    echo "STOP: rt_sentinel_agent or sentinel_resmgr is already running (pidin | grep sentinel); end it with kill -9 first"
    exit 1
fi

{
echo "# /dev/sentinel demo on a QNX 8.0 QEMU guest"
echo '$ uname -a'; uname -a
$AGENT > /tmp/agent_rm.log 2>&1 &
APID=$!
sleep 1
$RESMGR > /tmp/resmgr_rm.log 2>&1 &
RPID=$!
sleep 3
echo '$ ls -l /dev/sentinel'; ls -l /dev/sentinel
echo '$ cat /dev/sentinel'; cat /dev/sentinel
sleep 1
echo '$ cat /dev/sentinel      (1 s later; seq should be about 20 higher)'; cat /dev/sentinel
echo '$ pidin | grep sentinel'; pidin | grep sentinel
echo "--- SIGTERM to the agent (pid $APID); the resource manager keeps running"
kill $APID
sleep 2
echo '$ pidin | grep rt_sentinel   (empty = the agent ended)'; pidin | grep rt_sentinel
echo '$ cat /dev/sentinel          (agent gone: no stale frame)'; cat /dev/sentinel
echo "--- start a new agent"
$AGENT > /tmp/agent_rm2.log 2>&1 &
APID2=$!
sleep 4
echo '$ cat /dev/sentinel          (new agent: seq starts again from a small number)'; cat /dev/sentinel
echo "--- SIGTERM to the resource manager (pid $RPID)"
kill $RPID
sleep 2
echo '$ ls -l /dev/sentinel'; ls -l /dev/sentinel
echo '$ pidin | grep sentinel'; pidin | grep sentinel
echo "--- cleanup: kill -9 on the second agent (pid $APID2), which has no client"
kill -9 $APID2
sleep 1
echo '$ pidin | grep sentinel'; pidin | grep sentinel
echo "--- resource manager log"
cat /tmp/resmgr_rm.log
} > "$OUT" 2>&1
cat "$OUT"
