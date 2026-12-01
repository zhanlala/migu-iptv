# 咪咕直播列表

中国移动 iTV（咪视通）的 45 个直播频道，播放器直接连中国移动，不经过任何中转。

- **咪咕**：至臻视界4K、咪视界4K、咪视界3D、睛彩竞技、睛彩篮球、睛彩青少、睛彩广场舞
- **咪咕赛事**：咪咕直播01–38，有比赛时直播，平时轮播

**联通、电信等非移动网络，播放前必须先做一项设置：把一个域名指向中国移动 CDN（见下文），否则播不了。** 移动宽带、移动手机网络一般不用设置。

最近一次检查：2026-12-01，45 个频道全部能播。

## 订阅地址

| 格式 | 适用 | 地址 |
|---|---|---|
| M3U | TiviMate、Kodi、APTV、PotPlayer 等 | `https://raw.githubusercontent.com/zhanlala/migu-iptv/main/migu.m3u` |
| TXT | DIYP、影视仓等 | `https://raw.githubusercontent.com/zhanlala/migu-iptv/main/migu.txt` |

打不开 `raw.githubusercontent.com` 时，把地址前缀换成 `https://cdn.jsdelivr.net/gh/zhanlala/migu-iptv@main/`。jsDelivr 有缓存，仓库更新后它最多晚一天。

## 为什么要设置

播放地址先访问 `gslbserv.itv.cmvideo.cn`，它会跳转到 `cache.ott.fifalive.itv.cmvideo.cn`。

- 后面这个域名的 DNS 按查询者的网络给结果：移动宽带、移动手机网络会解析到移动 CDN，能直接播。
- 联通、电信等其他网络一律解析成 `1.1.1.1`，播不了。用哪家公共 DNS 都一样。
- 所以非移动网络要自己把它指向移动 CDN，例如：

```
39.135.122.182 cache.ott.fifalive.itv.cmvideo.cn
```

只改这一个域名，`gslbserv.itv.cmvideo.cn` 不要动。

## 用哪个 IP

**推荐：运行 `python build.py --find-ip`。** 它会做三件事：

1. 用阿里 DNS 按你的网络查询。如果你在移动网络、能直接解析，它会告诉你不用设置。
2. 查出移动给你这个网络分配的 CDN 节点。
3. 逐个测速，给出最快的那一行，照抄进 hosts 即可。

不想装 Python 的话，先关掉 Clash 等代理，再运行下面的命令，返回的几个 IP 任选一个：

```
nslookup base-v4v6-cm-miguvideo.e.cdn.chinamobile.com 223.5.5.5
```

- 这是咪咕 CDN 的域名。对联通、电信用户，它会解析到移动专门服务其他运营商用户的节点。
- 不同地区、运营商查到的不一样，用自己查到的最好。例如 2026-12-01：
  - 上海联通：`39.135.122.175`、`.177`、`.179`、`.182`
  - 上海电信：`39.135.122.175`、`.178`、`.181`、`.183`
- 以后这些 IP 连不上了，重新查一次换掉就行。
- 某个 IP 突然对你回 403（实测短时间请求几千次后出现过），换另一个即可。

下面几种设置方法任选一种。

## 方法一：路由器（全家设备都生效，推荐）

- **OpenWrt**：网络 → DHCP/DNS → 主机名（旧版在“网络 → 主机名”），添加一条：主机名 `cache.ott.fifalive.itv.cmvideo.cn`，IP `39.135.122.182`，保存并应用。
  - 也可以在 `/etc/dnsmasq.conf` 里加一行，然后运行 `/etc/init.d/dnsmasq restart`：

    ```
    address=/cache.ott.fifalive.itv.cmvideo.cn/39.135.122.182
    ```

- **AdGuard Home**：过滤器 → DNS 重写 → 添加：域名 `cache.ott.fifalive.itv.cmvideo.cn`，回答 `39.135.122.182`。
- **其他路由器**：找“自定义 hosts”“静态 DNS”“DNS 重写”之类的设置，填同样的域名和 IP。
- 路由器上的 OpenClash 等插件接管了 DNS 时，要加在插件自己的 hosts 里，写法见方法四。

设备要用路由器做 DNS：

- 不要在设备上手动填 `8.8.8.8`、`114.114.114.114` 这类 DNS。
- 手机的“私人 DNS”关掉或选“自动”。

## 方法二：电脑改 hosts 文件

- **Windows**：
  1. 用管理员身份打开记事本，编辑 `C:\Windows\System32\drivers\etc\hosts`。
  2. 在末尾加一行 `39.135.122.182 cache.ott.fifalive.itv.cmvideo.cn`，保存。
  3. 在命令行运行 `ipconfig /flushdns`。
- **macOS / Linux**：在 `/etc/hosts` 末尾加同样一行（要 sudo）。

电脑上开着 Clash 的 TUN（虚拟网卡）模式时，系统 hosts 不一定生效：mihomo 配置里 `use-system-hosts: false` 时不读系统 hosts。这种情况按方法四加到 Clash 里。

## 方法三：手机、电视上的 Clash Meta for Android

开着 Clash 时，DNS 由 Clash 接管，路由器的设置管不到，要在 Clash 里加。用“覆写”加，更新订阅也不会丢：

1. 打开 Clash Meta for Android → 设置 → 覆写。
2. 常规 → Hosts：
   1. 点右上角的“＋”。
   2. 键填 `cache.ott.fifalive.itv.cmvideo.cn`，值填 `39.135.122.182`，点确认。值必须填 IP，填域名不生效。
   3. 再点底部的“确认”保存。
3. DNS：
   - “策略”保持“不修改”。选“使用内置”的话，下面的选项会变灰。
   - “使用 Hosts”选“已启用”。
4. 回到主页，停止再启动一次。

还是播不了的话：

- **规则**：这个域名要走直连。一般订阅都有 `GEOIP,CN,DIRECT`，hosts 指向的是国内 IP，会自动直连。
  - 临时把模式切成“直连”试试。直连能播，说明订阅规则把它送去了代理节点，节点那边会把域名解析成 `1.1.1.1`。
  - 这时要换一个带国内直连规则的订阅，或在规则最前面加 `DOMAIN-SUFFIX,cmvideo.cn,DIRECT`。
- **私人 DNS**：把手机设置里的“私人 DNS”关掉再试。

## 方法四：其他 Clash / mihomo 客户端

适用于 Clash Verge Rev、OpenClash、FlClash 等。在配置里加下面几行，最好写进客户端的扩展配置或覆写配置，这样更新订阅不会丢：

```yaml
hosts:
  cache.ott.fifalive.itv.cmvideo.cn: 39.135.122.182
dns:
  use-hosts: true
```

规则要让 `cmvideo.cn` 直连，说明见方法三的“规则”。

iPhone 上的 Surge、Loon、Stash、Shadowrocket 也有 hosts（主机映射）设置，填同样的域名和 IP。

## 检查设置是否生效

- **最直接**：播放“至臻视界4K”。
- **路由器或 hosts 方法**：在电脑上运行 `ping cache.ott.fifalive.itv.cmvideo.cn`，显示的 IP 是 `39.135.x.x` 就对了。ping 不通没关系，只看 IP。
- 开着 Clash 时，ping 显示的是 `198.18.x.x`（Clash 的虚拟 IP），这个方法看不出来，直接播放试。

## 维护

频道表在 `channels.txt`，每行是 `分组|台名|Contentid|台标`。改完运行：

```
python build.py                    # 生成 migu.m3u 和 migu.txt
python build.py --check            # 生成后逐个检查频道
python build.py --check --ip 39.135.122.179 睛彩竞技   # 换个 CDN IP、只查一个台
python build.py --find-ip          # 查自己网络该用哪个 CDN IP 并测速
```

- 只用 Python 标准库。
- 检查不依赖本机 hosts：脚本先向 gslbserv 要播放地址，再直接连 CDN 的 IP 取清单和分片。
- 检查要在国内网络下跑。

## 说明

- 地址里的 `stbId` 是必填参数，值随意，不带会返回 403。
- 本仓库只整理公开的播放地址，不存储、不转发任何视频，仅供学习交流。节目版权归中国移动咪咕所有。
