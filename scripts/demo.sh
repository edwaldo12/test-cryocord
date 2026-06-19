#!/usr/bin/env bash
# End-to-end walkthrough of the CRM → ERPNext pipeline against a running API.
#   API=http://localhost:8000 ./scripts/demo.sh         # full pipeline
#   API=http://localhost:8000 ./scripts/demo.sh seed    # just seed some data
set -euo pipefail

API="${API:-http://localhost:8000}"
jq_id() { python3 -c "import sys,json;print(json.load(sys.stdin)['$1'])"; }
post() { curl -fsS "$API$1" -H 'Content-Type: application/json' -d "$2"; }
say() { printf "\n\033[36m== %s ==\033[0m\n" "$1"; }

say "Health"; curl -fsS "$API/health"; echo

say "Create lead"
LEAD=$(post /leads '{"name":"John Tan","email":"john@example.com","phone":"+60123456789","source":"website","assigned_to":"salesperson_1"}')
echo "$LEAD"; LID=$(echo "$LEAD" | jq_id id)

say "Advance lead to NEGOTIATION"
curl -fsS -X PATCH "$API/leads/$LID/stage" -H 'Content-Type: application/json' -d '{"stage":"NEGOTIATION"}'; echo

say "Create contract"
CONTRACT=$(post /contracts "{\"lead_id\":$LID,\"customer_name\":\"John Tan\",\"contract_title\":\"Service Package A\",\"amount\":50000,\"currency\":\"MYR\"}")
echo "$CONTRACT"; CID=$(echo "$CONTRACT" | jq_id id)

if [ "${1:-}" = "seed" ]; then
  say "Seeded lead #$LID and contract #$CID"; exit 0
fi

say "Sign contract (queues the ERPNext invoice)"
curl -fsS -X POST "$API/contracts/$CID/sign"; echo

say "Drain the invoice outbox now"
curl -fsS -X POST "$API/admin/process-outbox"; echo

say "Contract after invoicing (note erpnext_invoice_id)"
curl -fsS "$API/contracts/$CID"; echo

say "Payment webhook"
post /webhooks/payment "{\"contract_id\":$CID,\"payment_status\":\"PAID\",\"amount\":50000,\"currency\":\"MYR\",\"provider_event_id\":\"payment_event_001\"}"; echo

say "Final contract state"
curl -fsS "$API/contracts/$CID"; echo
