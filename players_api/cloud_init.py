"""Run once using an authorized YDB service identity; never from an HTTP route."""
import argparse
import os
from pathlib import Path
from .ydb_store import YdbRecords, initialize
from .media import S3

def main():
    p=argparse.ArgumentParser(description=__doc__)
    source=p.add_mutually_exclusive_group(required=True)
    source.add_argument("--sqlite",type=Path)
    source.add_argument("--empty",action="store_true")
    p.add_argument("--confirm",action="store_true",required=True)
    args=p.parse_args()
    if args.sqlite and not args.sqlite.is_file(): p.error("SQLite source not found")
    import ydb.iam
    keyfile=os.getenv("YDB_SERVICE_ACCOUNT_KEY_FILE_CREDENTIALS")
    credentials=ydb.iam.ServiceAccountCredentials.from_file(keyfile) if keyfile else None
    print("Initialized revision:",initialize(YdbRecords(credentials=credentials),S3(os.environ["S3_BUCKET"]),args.sqlite))

if __name__=="__main__": main()
