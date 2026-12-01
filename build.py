#!/usr/bin/env python3
"""由 channels.txt 生成 migu.m3u 和 migu.txt；加 --check 时逐个检查频道能不能播。

    python build.py                          生成列表
    python build.py --check                  生成列表，再检查全部频道
    python build.py --check --ip 39.135.122.177 睛彩竞技 咪咕直播01
                                             用指定的 CDN IP 只查这两个台

检查不依赖本机的 hosts：脚本先向 gslbserv 要播放地址，再直接连移动 CDN 的 IP 取清单和最新一个分片。
要在国内网络下跑；只用 Python 标准库，不走系统代理。
"""
import argparse
import http.client
import os
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
# stbId 必须带（不带返回 403），值随意
URL = ('http://gslbserv.itv.cmvideo.cn/index.m3u8?channel-id=FifastbLive&Contentid={cid}'
       '&livemode=1&stbId=iptv')
CDN_IP = '39.135.122.182'
UA = 'okhttp/4.12.0'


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


def main():
    ap = argparse.ArgumentParser(description='生成咪咕直播列表，并可检查频道')
    ap.add_argument('--check', action='store_true', help='检查频道能不能播')
    ap.add_argument('--ip', default=CDN_IP, help='检查时直连的移动 CDN IP，默认 %s' % CDN_IP)
    ap.add_argument('names', nargs='*', help='只检查这几个台')
    args = ap.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    rows = load()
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
