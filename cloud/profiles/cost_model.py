"""Monthly estimate from measured usage. Rates configurable; does not query Billing."""
import argparse

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("calls","gateway","ru","ram-gib-hours","cpu-hours","stored-gib","registry-gib","egress-gib","s3-reads","s3-writes"):
        p.add_argument("--"+name,type=float,default=0)
    # Enter the current effective tariff from your billing account. Free allowances
    # are shared with other services/projects, especially Minecraft backups.
    for name in ("calls","gateway","ru","ram-gib-hours","cpu-hours","stored-gib","registry-gib","egress-gib","s3-reads","s3-writes"):
        p.add_argument("--free-"+name,type=float,default=0)
        p.add_argument("--rate-"+name,type=float,required=True,help="RUB per single unit, not per million")
    args=vars(p.parse_args())
    total=0
    for name in ("calls","gateway","ru","ram_gib_hours","cpu_hours","stored_gib","registry_gib","egress_gib","s3_reads","s3_writes"):
        if min(args[name],args["free_"+name],args["rate_"+name])<0: p.error("Negative input")
        value=max(0,args[name]-args["free_"+name])*args["rate_"+name]
        total+=value
        print(f"{name:20s} {value:9.2f} RUB")
    print(f"Estimated total: {total:.2f} RUB (excludes unentered services/taxes)")
    if total>100: print("WARNING: exceeds target 100 RUB/month")

if __name__=="__main__": main()
