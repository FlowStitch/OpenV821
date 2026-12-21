awk '/^cpu / { print "cpu_total=" $2+$3+$4+$5+$6+$7+$8+$9; print "cpu_idle=" $5+$6 }' /proc/stat
awk '{print "load1=" $1; print "load5=" $2; print "load15=" $3}' /proc/loadavg
printf "warnings="; dmesg | grep -Ei 'WARNING:|WARN_ON|Kernel warning' | awk 'END {print NR+0}'
process_sample() {
    label=$1
    pid=$2
    case "$pid" in ''|*[!0-9]*) return ;; esac
    awk -v label="$label" -v pid="$pid" '
        { sub(/^[0-9]+ \(.*\) /,""); print label "_pid=" pid
          print label "_ticks=" $12+$13; print label "_start=" $20 }' "/proc/$pid/stat" 2>/dev/null
    awk -v label="$label" '/^VmRSS:/ {print label "_rss=" $2}' "/proc/$pid/status" 2>/dev/null
}
process_sample mjpeg "$(pidof mjpeg 2>/dev/null | cut -d " " -f 1)"
process_sample shell "$(cat /var/run/dropbear.pid 2>/dev/null)"
process_sample tunnel "$(cat /var/run/dropbear-web.pid 2>/dev/null)"
true
