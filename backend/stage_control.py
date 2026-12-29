"""Start, stop and inspect this workstation's isolated staging stack."""
import argparse
import os
import re
import secrets
import subprocess
import time
from pathlib import Path

from dotenv import dotenv_values

root=Path(__file__).resolve().parent.parent
state=root/".staging"
args=["docker","compose","-f","compose.staging.yaml"]
env={**os.environ}
env["SARVAM_API_KEY"]=os.environ.get("SARVAM_API_KEY") or dotenv_values(root/".env").get("SARVAM_API_KEY") or ""
env.pop("STAGE_URL",None)


def compose(*options,read=False):
    p=subprocess.run([*args,*options],cwd=root,env=env,check=True,
                     stdout=subprocess.PIPE if read else None,text=True)
    return p.stdout


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["init","tunnel","app","status","stop","start","build"])
    action=parser.parse_args().action
    if action=="stop":
        compose("down")
        return
    if not env["SARVAM_API_KEY"]:
        raise SystemExit("Missing SARVAM_API_KEY")
    state.mkdir(mode=0o700,exist_ok=True)
    for name in ("access","postgres"):
        path=state/(name+".txt")
        if not path.exists():
            with os.fdopen(os.open(path,os.O_WRONLY|os.O_EXCL|os.O_CREAT,0o600),"w") as file:
                file.write(secrets.token_urlsafe(24))
    compose("config","--quiet")
    if action in ("tunnel","start"):
        compose("up","-d","tunnel")
        container=compose("ps","-q","tunnel",read=True).strip()
        started=subprocess.check_output(["docker","inspect","-f","{{.State.StartedAt}}",container],text=True).strip()
        for _ in range(45):
            logs=compose("logs","--since",started,"--no-color","tunnel",read=True)
            urls=re.findall(r"https://[a-z0-9-]+\.trycloudflare\.com\b",logs)
            if urls and "Registered tunnel connection" in logs.split(urls[-1])[-1]:
                (state/"url.txt").write_text(urls[-1])
                print("Staging origin:",urls[-1])
                break
            time.sleep(2)
        else:
            raise SystemExit("Tunnel unavailable. Check docker compose -f compose.staging.yaml logs tunnel.")
    if action in ("start","app","status"):
        env["STAGE_URL"]=(state/"url.txt").read_text().strip()
        if action!="status":
            compose("up","-d","--build","db","app")
        compose("ps")
        print(env["STAGE_URL"])
    if action=="build":
        compose("build","--quiet","app")


if __name__=="__main__":
    main()
