#!/system/bin/sh
COUNT=/data/adb/gmsfix-v5.bootcount
i=0
while [ "$(getprop sys.boot_completed)" != "1" ] && [ $i -lt 90 ]; do
  sleep 2
  i=$((i+1))
done
if [ "$(getprop sys.boot_completed)" = "1" ]; then
  rm -f "$COUNT"
fi
