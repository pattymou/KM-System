"""只設定本 DEV 容器 network namespace；應用啟動前永久移除 NET_ADMIN。"""
import ipaddress
import json
import os
import socket
import subprocess
import sys


def source_addresses(raw):
    values = [ipaddress.ip_network(x.strip(), strict=True) for x in raw.split(',') if x.strip()]
    if not values or any(v.version != 4 or v.prefixlen != 32 or v.network_address.is_unspecified or v.network_address.is_multicast for v in values):
        raise ValueError('入口必須明確列出核准 IPv4 /32，禁止整個網段')
    return sorted({str(v) for v in values})


def external_targets(raw, allowed_ports=(7443, 7444)):
    rows = json.loads(raw)
    if not isinstance(rows, list): raise ValueError('出站白名單格式錯誤')
    result = []
    for row in rows:
        ip = ipaddress.ip_address(row['ip'])
        ports = row['ports']
        if ip.version != 4 or ip.is_unspecified or ip.is_multicast or ip.is_loopback or not isinstance(ports, list) or not ports or any(type(p) is not int or p not in allowed_ports for p in ports):
            raise ValueError('僅允許核准 CSIT DEV HTTPS 端點')
        if not row.get('host') or set(x[4][0] for x in socket.getaddrinfo(row['host'], None, socket.AF_INET)) != {str(ip)}:
            raise ValueError('CSIT DEV 名稱與核准 IP 不符')
        result.extend((str(ip), str(p)) for p in sorted(set(ports)))
    return result


def shared_llm_targets(env):
    """僅為 Owner 明確核准的共用模型開一個精確目的地，不放寬 CSIT 白名單。"""
    from urllib.parse import urlsplit
    raw = env.get('KM_DEV_SHARED_LLM_EGRESS_JSON', '[]')
    if env.get('KM_DEV_SHARED_LLM_AUTHORIZED') != 'true':
        if json.loads(raw): raise ValueError('共用模型出站尚未核准')
        return []
    u = urlsplit(env.get('KM_CSIT_LLM_BASE_URL', ''))
    rows = json.loads(raw)
    if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password or u.query or u.fragment or not u.port or u.path != '/v1':
        raise ValueError('共用模型端點格式錯誤')
    if len(rows) != 1 or rows[0].get('host') != u.hostname or rows[0].get('ports') != [u.port]:
        raise ValueError('共用模型端點與核准白名單不符')
    return external_targets(raw, allowed_ports=(u.port,))


def main():
    if os.getenv('KM_ENV') != 'dev_isolated' or not os.path.exists('/proc/self/ns/net'):
        raise SystemExit('拒絕未識別 DEV 網路')
    def run(*args):
        subprocess.run(args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    allowed = set()
    for host in filter(None, os.getenv('KM_DEV_ALLOWED_SERVICE_HOSTS', '').split(',')):
        if not host.startswith('dev_'): raise SystemExit('拒絕非 DEV 服務')
        for info in socket.getaddrinfo(host, None, socket.AF_INET): allowed.add(str(ipaddress.ip_address(info[4][0])))
    # 在發布的 TLS socket 所在 namespace 檢查真實來源；Docker DNAT 或偽造轉送標頭不能繞過。
    sources = os.getenv('KM_DEV_INGRESS_SOURCES', '')
    if sources:
        for src in source_addresses(sources): run('iptables', '-A', 'INPUT', '-p', 'tcp', '--dport', '8443', '-s', src, '-j', 'ACCEPT')
        run('iptables', '-A', 'INPUT', '-p', 'tcp', '--dport', '8443', '-j', 'DROP')
        run('ip6tables', '-A', 'INPUT', '-p', 'tcp', '--dport', '8443', '-j', 'DROP')
    if os.getenv('KM_DEV_INGRESS_MODE') == 'lan' and not sources: raise SystemExit('LAN 入口缺少來源限制')
    run('iptables', '-P', 'OUTPUT', 'DROP')
    run('iptables', '-A', 'OUTPUT', '-m', 'conntrack', '--ctstate', 'ESTABLISHED,RELATED', '-j', 'ACCEPT')
    run('iptables', '-A', 'OUTPUT', '-d', '127.0.0.0/8', '-j', 'ACCEPT')
    for addr in sorted(allowed): run('iptables', '-A', 'OUTPUT', '-d', addr + '/32', '-j', 'ACCEPT')
    for addr, port in external_targets(os.getenv('KM_DEV_CSIT_EGRESS_JSON', '[]')) + shared_llm_targets(os.environ):
        run('iptables', '-A', 'OUTPUT', '-d', addr+'/32', '-p', 'tcp', '--dport', port, '-j', 'ACCEPT')
    run('ip6tables', '-P', 'OUTPUT', 'DROP')
    run('ip6tables', '-A', 'OUTPUT', '-m', 'conntrack', '--ctstate', 'ESTABLISHED,RELATED', '-j', 'ACCEPT')
    run('ip6tables', '-A', 'OUTPUT', '-d', '::1/128', '-j', 'ACCEPT')
    print('DEV 網路白名單已套用；移除網路管理能力。', flush=True)
    os.execvp('setpriv', ['setpriv', '--bounding-set=-net_admin,-setpcap', '--inh-caps=-all', '--ambient-caps=-all', '--', *sys.argv[1:]])


if __name__ == '__main__': main()
