#!/usr/bin/env bash
# Deploy the phone app to Cloudflare Workers (credential injected by the cloud proxy). Usage: ./deploy.sh
set -e; cd "$(dirname "$0")"
A=da89c71e100fe04ce5634b3cf6d7c363; NS=555df17f9da04ca3b47587c045e25516; N=hti
cat > /tmp/hti_meta.json <<J
{"main_module":"worker.js","compatibility_date":"2025-09-01","bindings":[{"type":"kv_namespace","name":"KV","namespace_id":"$NS"}],"keep_bindings":["secret_text"]}
J
curl -s -X PUT "https://api.cloudflare.com/client/v4/accounts/$A/workers/scripts/$N" -F "metadata=@/tmp/hti_meta.json;type=application/json" -F "worker.js=@worker.js;type=application/javascript+module" | python3 -c "import sys,json;d=json.load(sys.stdin);print('deploy',d['success'],d.get('errors'))"
curl -s -X POST -H "Content-Type: application/json" -d '{"enabled":true,"previews_enabled":false}' "https://api.cloudflare.com/client/v4/accounts/$A/workers/scripts/$N/subdomain" | python3 -c "import sys,json;d=json.load(sys.stdin);print('workers.dev',d['success'],d.get('errors'))"
