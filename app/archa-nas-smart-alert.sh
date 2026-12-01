#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Ondrej Holba
# Holbox NAS – hláška smartd (problém s diskem, neúspěšný test) → centrum upozornění (zvoneček).
# Volá smartd přes „-M exec“; proměnné SMARTD_* nastavuje smartd.
#
# Nečitelné (pending) sektory se nehlásí hned: některé SSD (např. Crucial MX500) mívají při údržbě
# na pozadí počet na chvíli 0→1→0. Hláška tedy odloží ověření o hodinu (systemd-run, argument
# „overit“); upozornění přijde jen tehdy, když nečitelné sektory na disku stále jsou.
# Ověření běží mimo půlhodinový rytmus smartd (70 min), počet čte několikrát po minutě a hlášení
# vynechá, když mezitím smartd sám ohlásil, že sektory zmizely (disk „bliká“ 0→1→0→1).
EV=/var/lib/archa-nas/events-in.jsonl
RECHECK_DELAY=4200
SAMPLES=5

emit() {  # level, what, text
    jq -cn --arg level "$1" --arg title "SMART ${SMARTD_DEVICE}: $2" \
        --arg text "$3" --argjson t "$(date +%s)" \
        '{src: "smart", level: $level, title: $title, text: $text, t: $t}' >> "$EV" 2>/dev/null
}

serial_of_info() { printf '%s\n' "$SMARTD_DEVICEINFO" | sed -n 's/.*S\/N:\([^,]*\).*/\1/p'; }

# zařízení podle sériového čísla (písmena /dev/sdX se mohou mezitím změnit, např. u USB)
find_dev() {
    sn=$1; dev=$SMARTD_DEVICE
    [ -n "$sn" ] || { echo "$dev"; return; }
    for d in "$SMARTD_DEVICE" /dev/sd? /dev/sd??; do
        [ -b "$d" ] || continue
        if smartctl -i $DT "$d" 2>/dev/null | grep -q "^Serial Number: *$sn\$"; then echo "$d"; return; fi
    done
    echo ""
}

pending_now() {  # vypíše počet nečitelných sektorů (atribut 197), prázdné = nejde zjistit
    smartctl -A $DT "$1" 2>/dev/null | awk '$1 == 197 { print $10; exit }'
}

DT=""
case "$SMARTD_DEVICETYPE" in ""|auto) ;; *) DT="-d $SMARTD_DEVICETYPE" ;; esac

if [ "$1" = "overit" ]; then
    SN=$(serial_of_info)
    DEV=$(find_dev "$SN")
    [ -n "$DEV" ] || exit 0                         # disk už není připojený – nic nehlásit
    # smartd mezitím hlásil „No more … pending“ → jen přechodné bliknutí, nehlásit
    if [ -n "$FIRST_T" ] && journalctl -q --no-pager -o cat -t smartd --since "@$FIRST_T" 2>/dev/null \
        | grep -q "^Device: ${SMARTD_DEVICE} .*No more .*pending"; then
        logger -t archa-nas-smart "${SMARTD_DEVICE} (${SN}): nečitelný sektor mezitím zmizel (přechodné) – bez upozornění"
        exit 0
    fi
    # několik vzorků po minutě – upozornit jen když je nenulový pokaždé
    i=0; N=""
    while [ $i -lt $SAMPLES ]; do
        [ $i -gt 0 ] && sleep 60
        n=$(pending_now "$DEV")
        case "$n" in ''|*[!0-9]*) N=""; break ;; esac
        [ "$n" = 0 ] && { N=0; break; }
        N=$n; i=$((i + 1))
    done
    case "$N" in
        ''|*[!0-9]*) emit bad "disk má nečitelné sektory" "${SMARTD_DEVICEINFO} – ${SMARTD_MESSAGE}" ;;
        0) logger -t archa-nas-smart "${SMARTD_DEVICE} (${SN}): nečitelný sektor po ověření zmizel – bez upozornění" ;;
        *) emit bad "disk má nečitelné sektory" "${SMARTD_DEVICEINFO} – nečitelné sektory: $N (trvá i po ověření)" ;;
    esac
    exit 0
fi

if [ "$SMARTD_FAILTYPE" = "CurrentPendingSector" ]; then
    SN=$(serial_of_info)
    UNIT="archa-nas-smart-overit-$(printf '%s' "${SN:-$SMARTD_DEVICE}" | tr -c 'A-Za-z0-9' '_')"
    if systemd-run --quiet --collect --unit="$UNIT" --on-active="$RECHECK_DELAY" \
        --setenv=SMARTD_DEVICE="$SMARTD_DEVICE" --setenv=SMARTD_DEVICETYPE="$SMARTD_DEVICETYPE" \
        --setenv=SMARTD_DEVICEINFO="$SMARTD_DEVICEINFO" --setenv=SMARTD_MESSAGE="$SMARTD_MESSAGE" \
        --setenv=FIRST_T="$(date +%s)" \
        /usr/lib/archa-nas/archa-nas-smart-alert.sh overit 2>/dev/null; then
        exit 0
    fi
    # ověření už čeká (stejná jednotka) → nic; jinak (systemd-run nejde) radši hlásit hned
    # (časovač čeká, nebo ověření právě běží)
    systemctl list-units --all --no-legend "$UNIT.timer" "$UNIT.service" 2>/dev/null | grep -q "$UNIT" && exit 0
fi

case "$SMARTD_FAILTYPE" in
    Temperature|FailedOpenDevice|FailedReadSmartData|FailedReadSmartErrorLog|FailedReadSmartSelfTestLog) LEVEL=warn ;;
    EmailTest) LEVEL=info ;;
    *) LEVEL=bad ;;
esac
case "$SMARTD_FAILTYPE" in
    Health|FailedHealthCheck) WHAT="disk hlásí blížící se selhání (SMART)" ;;
    SelfTest) WHAT="SMART test disku selhal" ;;
    CurrentPendingSector) WHAT="disk má nečitelné sektory" ;;
    OfflineUncorrectableSector) WHAT="disk má neopravitelné sektory" ;;
    Usage) WHAT="změnil se důležitý údaj SMART (sektory nebo chyby přenosu)" ;;
    ErrorCount) WHAT="disk zapsal nové chyby do svého záznamu" ;;
    Temperature) WHAT="disk je příliš horký" ;;
    *) WHAT="problém s diskem ($SMARTD_FAILTYPE)" ;;
esac
emit "$LEVEL" "$WHAT" "${SMARTD_DEVICEINFO} – ${SMARTD_MESSAGE}"
exit 0
