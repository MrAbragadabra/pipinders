# Budget controls — enable before DNS

Target: 100 RUB/month for Profiles, not a price guarantee. Set an independent cloud folder and billing report filter. In Billing → Budgets create a monthly expense budget (actual payable amount), 100 RUB, notifications at 25%, 50%, 75%, 100%, both administrators; do not include Minecraft backup folder in the filter. Budget notifications do not stop billing. Add a separate usage-cost budget if discounts mask growth.

- YDB: serverless on-demand, enable RU/s throttling with initial 10 RU/s (test legitimate bursts; raise only after reviewing cost), storage limit 1 GiB if available. No reserved capacity. In Monitoring track Units consumed, Requests, errors/throttling and latency. Measure actual RU for warm and cold roster, login, snapshots and photo finalize. This compatibility implementation reads durable revision each transaction and reloads all records on revision changes; expensive scans may defeat the budget. Reject production until measured.
- Containers: zero provisioned instances, 1 GiB, 1 core, concurrency 1, one instance per zone and two concurrent requests per zone. This is not a global monthly cap. Disable access logs, keep error logs, restrict log retention. Inspect invocation count, duration and RAM/CPU. Do not scrape /metrics every 15 seconds (creates paid invocations). Prefer native Yandex Monitoring; export aggregate data manually or at low frequency.
- Object Storage: private bucket separate from backups, initial max 2 GiB with a 1 GiB application reservation cap, staging/ expiration after 1 day, verify no lifecycle deletes profiles/. Set retention of backup objects separately. Alert on storage/traffic and read/write operations. Signed GET lasts 30 seconds; upload form 120 seconds. Admin account quota is still unlimited within the actual bucket capacity.
- Registry: retain current + one known-good revision, configure lifecycle of old images after successful rollbacks tests. Check Registry and Lockbox charges, certificate and gateway calls, log storage, egress, taxes. Shared free allowances may already be consumed by backups.
- Gateway: no unsupported legacy rate-limit extension. Use Smart Web Security if the threat model/cost justifies it; public traffic has financial DoS risk. Limits on scaling and RU/s do not bound Gateway billing. No automatic hard spending stop is configured.
- Review actual cost after 24 hours and 7 days, extrapolate at calendar-month scale with measured usage (cost_model.py with current tariff and remaining free allowances). If >100 RUB, keep social closed and stop or disable the API Gateway route after arranging admin access; monitor that invocations stop. Switch to previous static site and stop bridge. Keep DB and media backups until reviewed. Do not delete resources blindly.
- Maintenance: schedule authenticated POST /v1/bridge/cleanup once per hour from a trusted private runner/bridge, never put the token in the URL or logs. Staging lifecycle is independent. Check old processing/deleting rows, verify restore. S3 lifecycle alone does not release DB quota.

Official references:
- https://yandex.cloud/ru/docs/billing/operations/budgets
- https://yandex.cloud/ru/docs/billing/concepts/serverless-free-tier
- https://yandex.cloud/ru/docs/ydb/pricing/serverless
- https://yandex.cloud/ru/docs/storage/operations/buckets/limit-max-volume
- https://yandex.cloud/ru/docs/serverless-containers/operations/scaling-settings-add

## Optional budget creation

Run `python cloud/profiles/budget.py --billing-account ID --cloud ID --folder ID --recipients ADMIN_ID OTHER_ADMIN_ID --end-date YYYY-MM-DD` first (dry run; end date must be a future month end). After confirming the folder, recipients, currency RUB and no existing duplicate budget, provide a temporary authorized IAM token via YC_IAM_TOKEN and repeat with --apply. It sends a single budget creation request; verify the returned operation and budget in the console. No secrets in command arguments. No automatic hard stop or spend approval is implied. At 100% the budget's own notification fires; intermediate thresholds are 25/50/75%.
