#!/usr/bin/env python3
"""由 channels.txt 生成 migu.m3u 和 migu.txt；加 --check 时逐个检查频道能不能播。

    python build.py                          生成列表
    python build.py --check                  生成列表，再检查全部频道
    python build.py --check --ip 39.135.122.179 睛彩竞技 咪咕直播01
                                             用指定的 CDN IP 只查这两个台
    python build.py --find-ip                查自己网络该用哪个 CDN IP（不生成列表）

检查不依赖本机的 hosts：脚本先向 gslbserv 要播放地址，再直接连移动 CDN 的 IP 取清单和最新一个分片。
要在国内网络下跑；只用 Python 标准库，不走系统代理。
"""
import argparse
import http.client
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
# stbId 必须带（不带返回 403），值随意
URL = ('http://gslbserv.itv.cmvideo.cn/index.m3u8?channel-id=FifastbLive&Contentid={cid}'
       '&livemode=1&stbId=iptv')
CDN_IP = '39.135.122.182'
UA = 'okhttp/4.12.0'
# gslbserv 跳转到的域名。权威 DNS 只对移动用户给出真实地址，联通、电信等其他网络一律给 1.1.1.1
CACHE_HOST = 'cache.ott.fifalive.itv.cmvideo.cn'
# 咪咕的移动 CDN 域名。对其他网络的用户，会解析到移动专门服务“异网”用户的节点（CNAME 里带 cmforyw）
CDN_DOMAIN = 'base-v4v6-cm-miguvideo.e.cdn.chinamobile.com'


def load():
    rows = []
    with open(os.path.join(HERE, 'channels.txt'), encoding='utf-8') as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split('|')
            if len(parts) != 4 or not parts[2].isdigit():
                sys.exit('channels.txt 第 %d 行格式不对：%s' % (n, line))
            rows.append(dict(zip(('group', 'name', 'cid', 'logo'), parts)))
    return rows


def write(name, lines):
    path = os.path.join(HERE, name)
    with open(path + '.tmp', 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    os.replace(path + '.tmp', path)


def build(rows):
    m3u = ['#EXTM3U']
    txt, group = [], None
    for ch in rows:
        url = URL.format(cid=ch['cid'])
        m3u.append('#EXTINF:-1 tvg-name="%s" tvg-logo="%s" group-title="%s",%s'
                   % (ch['name'], ch['logo'], ch['group'], ch['name']))
        m3u.append(url)
        if ch['group'] != group:
            group = ch['group']
            txt.append('%s,#genre#' % group)
        txt.append('%s,%s' % (ch['name'], url))
    write('migu.m3u', m3u)
    write('migu.txt', txt)
    print('已生成 migu.m3u、migu.txt：%d 个频道' % len(rows))


def get(url, connect=None, limit=None):
    """GET，不跟随跳转。connect 是要直连的 IP（请求头里仍带原来的 Host）。返回 (状态, Location, 内容)。"""
    u = urllib.parse.urlsplit(url)
    conn = http.client.HTTPConnection(connect or u.hostname, u.port or 80, timeout=10)
    try:
        conn.request('GET', u.path + ('?' + u.query if u.query else ''),
                     headers={'Host': u.netloc, 'User-Agent': UA, 'Accept': '*/*'})
        resp = conn.getresponse()
        return resp.status, resp.getheader('Location'), resp.read(limit) if limit else resp.read()
    finally:
        conn.close()


def check_once(ch, ip):
    status, loc, _ = get(URL.format(cid=ch['cid']))
    if status not in (301, 302, 303, 307, 308) or not loc:
        return False, 'gslbserv 返回 %s' % status
    url = urllib.parse.urljoin(URL, loc)
    for _ in range(2):  # 主清单 → 子清单
        status, _, body = get(url, ip)
        text = body.decode('utf-8', 'replace')
        if status != 200 or '#EXTM3U' not in text:
            return False, '%s 清单 %s' % (urllib.parse.urlsplit(url).hostname, status)
        uris = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith('#')]
        if not uris:
            return False, '清单是空的'
        if '#EXT-X-STREAM-INF' not in text:
            break
        url = urllib.parse.urljoin(url, uris[-1])
    status, _, data = get(urllib.parse.urljoin(url, uris[-1]), ip, limit=188 * 1024)
    if status != 200 or data[:1] != b'G':
        return False, '分片 %s' % status
    return True, '%s 清单 %d 片，分片正常' % (urllib.parse.urlsplit(url).hostname, len(uris))


def check(ch, ip):
    for attempt in range(2):  # 第一次连 gslbserv 偶尔超时，再试一次
        try:
            ok, msg = check_once(ch, ip)
        except OSError as e:
            ok, msg = False, '%s %s' % (type(e).__name__, e)
        if ok:
            break
        time.sleep(2)
    return ok, msg


def doh(name):
    """用阿里 DNS（DoH，直连不走代理）查 A 记录。阿里 DNS 按发起查询的 IP 给结果，相当于用自己网络的身份去查。"""
    url = 'https://dns.alidns.com/resolve?name=%s&type=1' % name
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(url, headers={'Accept': 'application/dns-json'})
    with opener.open(req, timeout=10) as resp:
        answer = json.load(resp).get('Answer', [])
    return [a['data'] for a in answer if a.get('type') == 1]


def speed(ch, ip, loc):
    """从指定 IP 取一次清单和倒数第二个分片（最多 8 MB），返回 (能不能播, Mbps, 说明)。
    不用最新分片：它可能还在生成，第一个去取的要等，测出来偏慢。"""
    t = time.time()
    status, _, body = get(loc, ip)
    text = body.decode('utf-8', 'replace')
    uris = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith('#')]
    if status != 200 or not uris:
        return False, 0, '清单 %s' % status
    seg = uris[-2] if len(uris) > 1 else uris[-1]
    status, _, data = get(urllib.parse.urljoin(loc, seg), ip, limit=8 * 1024 * 1024)
    dt = time.time() - t
    if status != 200 or data[:1] != b'G':
        return False, 0, '分片 %s' % status
    mbps = len(data) * 8 / 1e6 / dt
    return True, mbps, '%.1f 秒取到 %.1f MB' % (dt, len(data) / 1e6)


def find_ip(rows):
    print('用阿里 DNS 按本机网络查询（开着代理时，要让 dns.alidns.com 直连，否则查到的是代理节点那边的结果）')
    direct = [ip for ip in doh(CACHE_HOST) if not ip.startswith('1.1.1.')]
    if direct:
        print('%s 在你的网络能直接解析到移动 CDN：%s' % (CACHE_HOST, '、'.join(direct)))
        print('一般是移动宽带或移动手机网络，不用设置 hosts。下面照样测一下速度。')
    else:
        print('%s 被解析成 1.1.1.1（非移动网络都这样），需要设置 hosts。' % CACHE_HOST)
    cands = list(dict.fromkeys(direct + doh(CDN_DOMAIN))) or [CDN_IP]
    # 用 4K 台测速，码率最高（约 31 Mbps）
    ch = next((r for r in rows if '4K' in r['name']), rows[0])
    status, loc, _ = get(URL.format(cid=ch['cid']))
    if not loc:
        sys.exit('gslbserv 返回 %s，取不到播放地址' % status)
    loc = urllib.parse.urljoin(URL, loc)
    print('候选 IP %d 个，用“%s”逐个测速：' % (len(cands), ch['name']))
    results = []
    for ip in cands:  # 一个一个测，别同时打太多请求
        try:
            ok, mbps, msg = speed(ch, ip, loc)
        except OSError as e:
            ok, mbps, msg = False, 0, '%s %s' % (type(e).__name__, e)
        results.append((ok, mbps, ip))
        print('  %-16s %s' % (ip, ('%.0f Mbps（%s）' % (mbps, msg)) if ok else '不能用：' + msg))
    good = sorted((r for r in results if r[0]), key=lambda r: -r[1])
    if not good:
        sys.exit('候选 IP 都不能用。可以换个时间再试，或用 --check --ip 试 README 里列的其他 IP。')
    best = good[0][2]
    print('\n推荐（最快的那个）：\n  %s %s' % (best, CACHE_HOST))
    if good[0][1] < 40:
        print('提示：4K 台约 31 Mbps，最快的也不到 40 Mbps，看 4K 可能会卡；单次测速有波动，可以多测几次。')


def main():
    ap = argparse.ArgumentParser(description='生成咪咕直播列表，并可检查频道')
    ap.add_argument('--check', action='store_true', help='检查频道能不能播')
    ap.add_argument('--ip', default=CDN_IP, help='检查时直连的移动 CDN IP，默认 %s' % CDN_IP)
    ap.add_argument('--find-ip', action='store_true', help='查自己网络该用哪个 CDN IP，并逐个测速')
    ap.add_argument('names', nargs='*', help='只检查这几个台')
    args = ap.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    rows = load()
    if args.find_ip:
        find_ip(rows)
        return
    build(rows)
    if not args.check:
        return
    todo = [ch for ch in rows if not args.names or ch['name'] in args.names]
    print('检查 %d 个频道（CDN %s）' % (len(todo), args.ip))
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda ch: check(ch, args.ip), todo))
    for ch, (ok, msg) in zip(todo, results):
        print('%s %s：%s' % ('OK  ' if ok else '失败', ch['name'], msg))
    bad = sum(1 for ok, _ in results if not ok)
    print('能播 %d 个，失败 %d 个' % (len(todo) - bad, bad))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
