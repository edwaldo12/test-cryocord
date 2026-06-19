#!/usr/bin/env bash
# Provision the dockerized ERPNext for the CRM and switch the backend to real mode.
#
# Prereq: the ERPNext overlay is already up, e.g.
#   docker compose -f docker-compose.yml -f docker-compose.erpnext.yml up -d
#
# Then:
#   ./scripts/erpnext-setup.sh
#
# It waits for ERPNext, runs the setup wizard (Company "My Company", MYR), mints
# an API key/secret for Administrator, writes them to .env (gitignored), and
# recreates backend + worker with ERPNEXT_MODE=real.
set -euo pipefail

DC="docker compose -f docker-compose.yml -f docker-compose.erpnext.yml"
SITE="${ERPNEXT_SITE:-frontend}"
ERP_URL="${ERPNEXT_PUBLIC_URL:-http://localhost:8080}"

echo "▶ Waiting for ERPNext API at $ERP_URL ..."
until curl -sf "$ERP_URL/api/method/ping" >/dev/null 2>&1; do sleep 3; done
echo "  ERPNext is up."

echo "▶ Running setup wizard (idempotent) ..."
$DC exec -T erpnext-backend bench --site "$SITE" console <<'PY' >/dev/null
import frappe
from frappe.desk.page.setup_wizard.setup_wizard import setup_complete
if not frappe.get_all("Company", limit=1):
    setup_complete({
        "language": "English", "country": "Malaysia",
        "timezone": "Asia/Kuala_Lumpur", "currency": "MYR",
        "company_name": "My Company", "company_abbr": "MC",
        "chart_of_accounts": "Standard",
        "fy_start_date": "2026-01-01", "fy_end_date": "2026-12-31",
        "full_name": "Administrator", "email": "Administrator",
    })
    frappe.db.commit()
PY
echo "  Company ready."

echo "▶ Minting API key/secret for Administrator ..."
OUT=$($DC exec -T erpnext-backend bench --site "$SITE" console <<'PY'
import frappe
u = frappe.get_doc("User", "Administrator")
key = u.api_key or frappe.generate_hash(length=15)
secret = frappe.generate_hash(length=15)
u.api_key = key; u.api_secret = secret
u.save(ignore_permissions=True); frappe.db.commit()
print("KV=" + key + ":" + secret)
PY
)
KV=$(echo "$OUT" | grep -o 'KV=[^ ]*' | head -1)
KEY="${KV#KV=}"; SECRET="${KEY##*:}"; KEY="${KEY%%:*}"
if [ -z "$KEY" ] || [ -z "$SECRET" ]; then echo "✗ failed to mint keys"; exit 1; fi
echo "  Keys minted."

echo "▶ Writing .env (gitignored) and switching to real mode ..."
cat > .env <<EOF
ERPNEXT_MODE=real
ERPNEXT_URL=http://erpnext:8080
ERPNEXT_API_KEY=$KEY
ERPNEXT_API_SECRET=$SECRET
ERPNEXT_COMPANY=My Company
ERPNEXT_VERSION=version-15
EOF

$DC up -d --no-deps backend worker >/dev/null 2>&1
echo "✓ Done. Backend is now integrated with the real ERPNext instance."
echo "  Verify: curl -s localhost:8000/health   (expect erpnext_mode=real, reachable=true)"
