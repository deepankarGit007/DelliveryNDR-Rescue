#!/bin/bash
# Records how the TMS sandbox really answers, in tms_probe.log (git-ignored).
# It changes the last 6 of your 2,000 sandbox shipments. Takes about 90 seconds.
cd "$(dirname "$0")/.." || exit 1
BASE=https://d2fx6o52qv8n2b.cloudfront.net
KEY=$(grep '^TMS_API_KEY=' .env | cut -d= -f2 | tr -d '\r" ')
[ -n "$KEY" ] || { echo "TMS_API_KEY is empty in .env"; exit 1; }
OUT=tms_probe.log
RUN=probe-$(date +%s)
: > "$OUT"

# call LABEL METHOD PATH [BODY] [IDEMPOTENCY_KEY]
call() {
  local args=(-s -i -m 30 -X "$2" -H "Authorization: Bearer $KEY") status
  [ -n "$4" ] && args+=(-H "Content-Type: application/json" -d "$4")
  [ -n "$5" ] && args+=(-H "Idempotency-Key: $5")
  echo "$1"
  for try in 1 2 3 4 5; do
    sleep 2.2   # stay under 30 requests a minute
    LAST=$(curl "${args[@]}" "$BASE$3")
    status=$(printf '%s' "$LAST" | head -1 | awk '{print $2}')
    { echo "=== $1 (try $try)"; echo "$2 $3 $4"
      printf '%s\n' "$LAST" | grep -viE '^(via|x-amz|x-cache|date)'; echo; } >> "$OUT"
    case "$status" in 5*|429|"") ;; *) return ;; esac
  done
}

call "last NDR page" GET "/v1/ndr?status=open&per_page=6&page=333"
AWBS=($(printf '%s' "$LAST" | grep -o '"awb":"[^"]*"' | cut -d'"' -f4))
[ ${#AWBS[@]} -ge 5 ] || { echo "Could not read shipments; see $OUT"; exit 1; }
S=/v1/shipments

day() { TZ=Asia/Kolkata date -v+"$1"d +%Y-%m-%d; }
D1=$(day 1); D2=$(day 2)
[ "$(TZ=Asia/Kolkata date -v+1d +%u)" = 7 ] && D1=$(day 3)
[ "$(TZ=Asia/Kolkata date -v+2d +%u)" = 7 ] && D2=$(day 3)

A=${AWBS[0]}
call "shipment before" GET "$S/$A"
call "reattempt" POST "$S/$A/reattempt" "{\"date\":\"$D1\",\"slot\":\"evening\",\"note\":\"probe\"}" "$RUN-1"
call "reattempt, same key again" POST "$S/$A/reattempt" "{\"date\":\"$D1\",\"slot\":\"evening\",\"note\":\"probe\"}" "$RUN-1"
call "reattempt, same key, other body" POST "$S/$A/reattempt" "{\"date\":\"$D2\",\"slot\":\"morning\",\"note\":\"probe\"}" "$RUN-1"
call "reattempt, new key" POST "$S/$A/reattempt" "{\"date\":\"$D2\",\"slot\":\"morning\",\"note\":\"probe\"}" "$RUN-2"
call "shipment after" GET "$S/$A"
call "NDR after reattempt" GET "/v1/ndr?awb=$A"
call "reattempt too far ahead" POST "$S/${AWBS[1]}/reattempt" "{\"date\":\"$(day 9)\",\"slot\":\"evening\",\"note\":\"probe\"}" "$RUN-3"

call "pincode good" GET "/v1/pincodes/560038"
call "pincode 5 digits" GET "/v1/pincodes/41102"
call "pincode unknown" GET "/v1/pincodes/999999"
call "address bad pincode" POST "$S/${AWBS[1]}/address" '{"line1":"Flat 1, Test Road","landmark":"SBI ATM","city":"Bengaluru","pincode":"999999"}' "$RUN-4"
call "address good" POST "$S/${AWBS[1]}/address" '{"line1":"Flat 1, Test Road","landmark":"SBI ATM","city":"Bengaluru","pincode":"560038"}' "$RUN-5"
call "shipment after address" GET "$S/${AWBS[1]}"

call "prepaid" POST "$S/${AWBS[2]}/payment-mode" '{"mode":"prepaid"}' "$RUN-6"
call "shipment after prepaid" GET "$S/${AWBS[2]}"
call "rto" POST "$S/${AWBS[3]}/rto" '{"reason":"customer does not want the order"}' "$RUN-8"
call "shipment after rto" GET "$S/${AWBS[3]}"
call "opt-out" POST "$S/${AWBS[4]}/opt-out" '{}' "$RUN-9"
call "shipment after opt-out" GET "$S/${AWBS[4]}"
call "unknown shipment" GET "$S/NOPE"
call "docs" GET "/"

grep -qF "$KEY" "$OUT" && { sed -i '' "s|$KEY|[KEY]|g" "$OUT"; }
echo "Done. Saved to $OUT"
