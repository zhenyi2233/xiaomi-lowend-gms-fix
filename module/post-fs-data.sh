#!/system/bin/sh
MODDIR=${0%/*}
COUNT=/data/adb/gmsfix-v5.bootcount
n=0
if [ -f "$COUNT" ]; then
  n=$(cat "$COUNT" 2>/dev/null)
  case "$n" in ''|*[!0-9]*) n=0;; esac
fi
n=$((n+1))
echo "$n" > "$COUNT"
if [ "$n" -ge 2 ]; then
  touch "$MODDIR/disable"
  echo "boot attempt $n did not complete; disabled for next boot" >> /data/local/tmp/gmsfix-v5-guard.log
fi
