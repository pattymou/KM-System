"""只設定本 DEV 容器 network namespace；應用啟動前永久移除 NET_ADMIN。"""
import ipaddress
import os
import socket
import subprocess
import sys

if os.getenv("KM_ENV") != "dev_isolated" or not os.path.exists("/proc/self/ns/net"):
    raise SystemExit("拒絕未識別 DEV 網路")

def run(*args):
    subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

allowed = set()
for host in filter(None, os.getenv("KM_DEV_ALLOWED_SERVICE_HOSTS", "").split(",")):
    if not host.startswith("dev_"):
        raise SystemExit("拒絕非 DEV 服務")
    for info in socket.getaddrinfo(host, None, socket.AF_INET):
        allowed.add(str(ipaddress.ip_address(info[4][0])))
run("iptables", "-P", "OUTPUT", "DROP")
run("iptables", "-A", "OUTPUT", "-m", "conntrack", "--ctstate", "ESTABLISHED,RELATED", "-j", "ACCEPT")
run("iptables", "-A", "OUTPUT", "-d", "127.0.0.0/8", "-j", "ACCEPT")
for addr in sorted(allowed):
    run("iptables", "-A", "OUTPUT", "-d", addr + "/32", "-j", "ACCEPT")
run("ip6tables", "-P", "OUTPUT", "DROP")
run("ip6tables", "-A", "OUTPUT", "-m", "conntrack", "--ctstate", "ESTABLISHED,RELATED", "-j", "ACCEPT")
run("ip6tables", "-A", "OUTPUT", "-d", "::1/128", "-j", "ACCEPT")
print("DEV 網路白名單已套用；移除網路管理能力。", flush=True)
os.execvp("setpriv", ["setpriv", "--bounding-set=-net_admin,-setpcap", "--inh-caps=-all", "--ambient-caps=-all", "--", *sys.argv[1:]])
