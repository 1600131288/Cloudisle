# 云屿 Cloudisle

免费节点一键连，本机客户端 + sing-box 内核。

Windows 10/11，只需要 Python 3.8+，不装任何第三方库。

## 下载

Windows 直接装，不用配环境：

**[⬇ Cloudisle-1.4.16-Setup.exe](https://github.com/1600131288/FeiyuAccel/releases/download/v1.4.16/Cloudisle-1.4.16-Setup.exe)** — 安装包，双击 → 选目录 → 装完自动建快捷方式（115 MB，内置内核、规则集与 5000+ 节点快照）

**[⬇ Cloudisle-Uninstaller-1.4.16.exe](https://github.com/1600131288/FeiyuAccel/releases/download/v1.4.16/Cloudisle-Uninstaller-1.4.16.exe)** — 独立卸载器（30 MB，安装时已自动复制进程序目录，一般不用单独下载）

静默安装：`Cloudisle-1.4.16-Setup.exe --dir "D:\Cloudisle"`

## 从源码运行

```bash
git clone https://github.com/1600131288/FeiyuAccel.git Cloudisle
cd Cloudisle
python setup_core.py     # 下载 sing-box 内核到 core\sing-box.exe（约 80MB）
```

仓库里不带内核二进制，`setup_core.py` 会从 sing-box 官方 release 下载并自检。
下载慢可以挂个代理再跑，或者手动下
`sing-box-1.14.9-windows-amd64.zip` 解压后把 `sing-box.exe` 放进 `core\`。

然后双击 `start.bat`。

## 用法

- 打开方式：双击 `start.bat`
- 全局模式：右键 `管理员运行.bat` → 以管理员身份运行，勾上 TUN 模式（游戏、UWP 应用走代理）
- 关掉窗口会自动撤销系统代理、杀掉内核，不会留下断网残留

---

## 智能连接怎么选节点

不是「延迟最低就选它」——免费节点里延迟低的往往只有 0.07 MB/s 的小水管。实际走三轮：

1. **候选池**：按 `nodes.json` 里历史实测带宽（`_speed`）挑最高的 15 个
2. **延迟筛**：批量测 TCP 延迟，剔掉挂掉的，取最快的 6 个
3. **带宽决赛**：对这 6 个跑真实 HTTPS 下载（5 秒 × 单线程 × 3 并发），
   按 `带宽 × 100 − 延迟/20` 打分，综合最好的胜出

连上之后会做一次出口 IP 校验，不通就**自动换下一个候选**，最多试完整个决赛名单。

顶部「实测」列就是带宽决赛的成绩，单位 MB/s。点表头可以按它排序。

## 现在能跑多快

实测（2026-12-12，电信宽带）：

| 场景 | 速度 |
|---|---|
| 原 vless 日本节点 | 0.07 MB/s（基本没法用） |
| 现在自动选的 ss 节点 | 单连接 0.4–0.9 MB/s |
| 同时 4 个连接 | 合计 0.8–1.3 MB/s |

约等于 3–8 Mbps，1080p 视频不卡，网页秒开。

**为什么快不起来**：免费节点里能跑的就 202.50.253.x 这一台（9 个端口是同一台机器），
整机出口带宽就 1 MB/s 左右，人多就掉。这是免费资源的物理上限，换客户端、换协议都没用。

## 手动挑更快的

1. 列表默认按实测带宽降序，**越靠上越快**
2. 点「测速前 50」会重新测一批延迟，再手动双击想要的节点
3. 双击任意行 = 连它；连上后看左下日志的「出口 IP」，出现国家名才算通
4. 节点挂了别慌，点「获取免费节点」拉新订阅，会自动合并去重

## 订阅 / 分享链接

顶部输入框粘贴以下任意内容，回车即导入：

- 订阅链接：`https://...`（v2ray/clash 订阅都行）
- 单条分享链接：`vless://` `vmess://` `trojan://` `ss://` `hysteria2://` `hy2://`
- 多条混合粘贴：一行一条，自动识别

支持 reality / ws / grpc / httpupgrade 传输，clash yaml 也能解析。

## 出问题了

**整机上不了网**（关软件后还上不了）
- 说明系统代理没撤销。重新开一次软件，它会自动检测并清掉残留；
  或者手动：设置 → 网络和 Internet → 代理 → 关掉「使用代理服务器」

**连上但打不开网页**
- 看日志有没有「出口 IP」。有 = 节点通但目标网站被墙在该节点之外，换个节点
- 没有 = 节点半死，双击下一个

**TUN 模式报错**
- 必须管理员运行，且 Win10 1809 以上。普通权限开不了 TUN

**内核起不来**
- `D:\Cloudisle\logs\sing-box.log` 看最后几行，多半是节点参数不对，删掉那个节点即可

## 目录

```
D:\Cloudisle\
├── start.bat          普通启动
├── 管理员运行.bat      TUN 模式启动
├── app.py             界面（tkinter，深色主题）
├── feiyu_core.py      节点解析 / 配置生成 / 测速 / 系统代理
├── core\sing-box.exe  内核 1.14.9
├── data\
│   ├── nodes.json     节点库（含 _speed 实测带宽）
│   ├── settings.json  上次连接、端口、勾选状态
│   └── sing-box.log   内核日志
└── logs\
```

端口：混合代理 7890（HTTP + SOCKS5），Clash API 9199。
测速时会临时起独立内核，占 8300+ 端口，测完自动关。

## 自己打包

```bash
pip install pyinstaller pillow
python make_icon.py                    # 生成 assets/icon.ico
pyinstaller --noconfirm --windowed --name Cloudisle --icon assets/icon.ico app.py
# 把 core/ data/nodes.json assets/ README.md 复制进 dist/Cloudisle/
python pack_payload.py                 # 打 payload.zip
pyinstaller --noconfirm --onefile --windowed --name Cloudisle-1.4.15-Setup --icon assets/icon.ico \
    --add-data "payload.zip;." --add-data "assets/icon.ico;." --add-data "assets/icon.png;." installer.py
```

生成的 `dist_setup/Cloudisle-1.4.16-Setup.exe` 就是安装包。
