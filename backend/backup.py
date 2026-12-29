"""Create a new private PostgreSQL archive and validate its table of contents."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess

from .db import connect


def tool(name):
    installed=shutil.which(name)
    if installed:
        return installed
    root=Path(os.environ.get("ProgramFiles","C:/Program Files"))/"PostgreSQL"
    for path in sorted(root.glob("*/bin/"+name+".exe"),reverse=True):
        return str(path)
    raise SystemExit("Install PostgreSQL client tools or add their bin directory to PATH.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    parser.add_argument("--schema-only",action="store_true",help="Rehearse with no application data")
    args=parser.parse_args()
    url=connect().url
    if url.get_backend_name()!="postgresql":
        raise SystemExit("Configure PostgreSQL first.")
    if not url.database or not url.username or not url.host:
        raise SystemExit("Set the database name, username and host in DATABASE_URL.")
    env={**os.environ,"PGHOST":url.host,"PGDATABASE":url.database,"PGUSER":url.username,
         "PGPORT":str(url.port or 5432),"PGCONNECT_TIMEOUT":"10"}
    if url.password:
        env["PGPASSWORD"]=url.password
    for key in ("sslmode","sslcert","sslkey","sslrootcert"):
        if key in url.query:
            env["PG"+key.upper()]=url.query[key]
    dump=tool("pg_dump")
    restore=tool("pg_restore")
    flags=["--schema-only"] if args.schema_only else []
    # Never overwrite a prior archive. A failure produces no verified output.
    with os.fdopen(os.open(args.file,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"wb") as output:
        subprocess.run([dump,"--no-password","--format=custom",*flags],env=env,stdout=output,check=True)
    result=subprocess.run([restore,"--list",str(args.file)],capture_output=True,check=True)
    if not all(k in result.stdout for k in (b"TABLE public lessons ",b"TABLE public accounts ")):
        raise SystemExit("Archive is missing core tables.")
    print("Archive catalog verified.","Schema only." if args.schema_only else "Includes private data.")


if __name__=="__main__":
    main()
