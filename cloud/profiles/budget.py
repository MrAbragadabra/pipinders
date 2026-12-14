"""Print a scoped monthly Yandex Billing budget; --apply explicitly creates it."""
import argparse
import calendar
import datetime
import json
import os
import urllib.request

def payload(args):
    end=datetime.date.fromisoformat(args.end_date)
    if end<datetime.date.today() or end.day!=calendar.monthrange(end.year,end.month)[1]:
        raise ValueError("End date must be a future/current month end")
    return {"billingAccountId":args.billing_account,"name":"pipinders-profiles-monthly",
            "expenseBudgetSpec":{"resetPeriod":"MONTHLY","amount":"100",
                "notificationUserAccountIds":args.recipients,"endDate":args.end_date,
                "thresholdRules":[{"type":"PERCENT","amount":str(n),"notificationUserAccountIds":args.recipients}
                                  for n in (25,50,75)],
                "filter":{"cloudFoldersFilters":[{"cloudId":args.cloud,"folderIds":[args.folder]}]}}}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("billing-account","cloud","folder","end-date"):
        p.add_argument("--"+name,required=True)
    p.add_argument("--recipients",nargs="+",required=True)
    p.add_argument("--apply",action="store_true")
    args=p.parse_args()
    body=payload(args)
    if not args.apply:
        print(json.dumps(body,indent=2))
        return
    token=os.environ["YC_IAM_TOKEN"]
    request=urllib.request.Request("https://billing.api.cloud.yandex.net/billing/v1/budgets",
        data=json.dumps(body).encode(),headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
    with urllib.request.urlopen(request,timeout=20) as response:
        result=json.load(response)
    if result.get("error"): raise RuntimeError("Budget API returned an error")
    print("Budget operation:",result["id"],"done:",result.get("done"),"(verify result in Billing; do not blindly repeat)")

if __name__=="__main__": main()
