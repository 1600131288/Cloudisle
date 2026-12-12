# -*- coding: utf-8 -*-
"""界面多语言。

设计：key 就是中文原文本身。
  · 不用维护 key 清单，源码里 T("检查更新") 一眼看得懂；
  · 漏翻的串自动回退中文，永远不会出现空白或裸 key；
  · 加语言只要往 LANGS 里塞一个 dict，不用动源码。

日志区不翻译（技术日志保持中文更利于贴给别人看）。
"""

import locale

DEFAULT = "zh_CN"
ORDER = ["zh_CN", "zh_TW", "en", "ja"]
LANG_NAMES = {"zh_CN": "简体中文", "zh_TW": "繁體中文", "en": "English", "ja": "日本語"}

EN = {
    "免费节点 · 一键连": "Free nodes · one-click",
    "未连接": "Not connected",
    "已连接": "Connected",
    "连接中": "Connecting",
    "出口: -": "Exit: -",
    "出口: ": "Exit: ",
    "就绪": "Ready",
    "智能连接": "Smart Connect",
    "连接选中": "Connect Selected",
    "断开": "Disconnect",
    "测延迟": "Test Latency",
    "测速前50": "Speed Test Top 50",
    "清空节点": "Clear Nodes",
    "获取免费节点": "Get Free Nodes",
    "粘贴节点": "Paste Nodes",
    "导入订阅": "Import Subscription",
    "导入": "Import",
    "重启": "Restart",
    "检查更新": "Check for Updates",
    "检查中…": "Checking…",
    "更新到 ": "Update to ",
    "更新到 v": "Update to v",
    "下载中…": "Downloading…",
    "取消": "Cancel",
    "确定": "OK",
    "保存": "Save",
    "恢复默认": "Restore Defaults",
    "浏览": "Browse",
    "开始安装": "Install",
    "完成": "Done",
    "重试": "Retry",
    "打开目录": "Open Folder",
    "安装中…": "Installing…",
    "节点名": "Node",
    "协议": "Protocol",
    "服务器": "Server",
    "延迟": "Latency",
    "实测": "Speed",
    "系统代理": "System Proxy",
    "TUN 全机接管": "TUN Mode (all apps)",
    "开机自启": "Start at Login",
    "设置": "Settings",
    "启动": "Startup",
    "开机自动启动 (登录 Windows 后自动运行)": "Launch at sign-in (runs automatically after Windows login)",
    "开启后会在登录时静默缩到托盘，不弹窗口": "When enabled it starts quietly in the tray without showing the window",
    "关闭窗口时": "When closing the window",
    "最小化到托盘": "Minimize to tray",
    "缩进右下角，代理继续工作（推荐）": "Hides to the corner, proxy keeps running (recommended)",
    "直接退出程序": "Quit the app",
    "断开连接并关掉系统代理": "Disconnects and turns off the system proxy",
    "检查更新 / 下载": "Updates & downloads",
    "自动": "Auto",
    "直连和镜像同时试，谁快用谁（推荐）": "Try GitHub and mirrors at the same time, use whichever answers first (recommended)",
    "只走 GitHub 直连": "GitHub direct only",
    "不碰第三方镜像，网络不好时可能失败": "No third-party mirrors, may fail on a bad network",
    "只走加速镜像": "Mirror only",
    "全程走镜像，不直连 GitHub": "Always use a mirror, never GitHub directly",
    "界面语言": "Language",
    "改完重启程序生效": "Takes effect after restart",
    "提示": "Notice",
    "先把订阅链接填到输入框里": "Paste a subscription link into the box first",
    "粘贴分享链接 / 订阅内容": "Paste share link / subscription",
    "先在列表里选一个节点": "Select a node in the list first",
    "先连接一个节点再测延迟": "Connect a node before testing latency",
    "还没有节点，先点「获取免费节点」": "No nodes yet — click \"Get Free Nodes\" first",
    "当前已是最新版本 v": "Already up to date — v",
    "重启程序": "Restart",
    "关掉内核和系统代理，然后自动重新打开。当前连接会断，两秒就回来。": "Stops the core and system proxy, then relaunches. The current connection drops and comes back in about two seconds.",
    "现在重启？": "Restart now?",
    "是否下载并安装 v": "Download and install v",
    "？": "?",
    "下载": "Download",
    "显示主窗口": "Show Main Window",
    "退出 FeiyuAccel": "Quit FeiyuAccel",
    "安装程序": "Setup",
    "安装向导": "Setup Wizard",
    "选择安装位置": "Choose install location",
    "免费节点一键连 · sing-box 内核": "Free nodes, one click · sing-box core",
    "需要约 ": "Requires about ",
    " MB 磁盘空间 · 内置 ": " MB of disk space · ",
    " 个免费节点": " free nodes bundled",
    "准备就绪": "Ready",
    "创建快捷方式": "Creating shortcuts",
    "注册卸载信息": "Registering uninstaller",
    "安装完成，点右上角关闭或点下面的按钮": "Installation complete — close the window or click the button below",
    "安装失败：": "Installation failed: ",
    "安装失败": "Installation failed",
    "已安装": "Installed",
    "卸载器写入失败: ": "Failed to write uninstaller: ",
    "释放文件  ": "Extracting  ",
    "简体中文": "简体中文",
    "繁體中文": "繁體中文",
    # 长文案：重启说明 / TUN 说明（逐字匹配，含换行）
    "关掉内核和系统代理，然后自动重新打开。当前连接会断，两秒就回来。\n\n下面这些情况重启一下就好：\n· 连上了但网页打不开，别的软件也没网\n· 日志卡着不动，内核假死\n· 节点列表显示不对、点不动\n· 关软件时被强杀，系统代理残留导致全机断网\n· 刚改完设置（TUN、端口），想让它立刻生效\n· 抓完新节点，想让列表重新排一遍\n\n现在重启？": "Stops the core and system proxy, then reopens everything. The current connection drops for about two seconds.\n\nA restart fixes these:\n· Connected but pages won't load, and other apps have no network either\n· Log frozen, core unresponsive\n· Node list looks wrong or won't respond to clicks\n· App was force-killed, the system proxy stayed on and the whole machine lost its connection\n· Just changed settings (TUN, ports) and want them applied right away\n· Just fetched new nodes and want the list re-sorted\n\nRestart now?",
    "不开 TUN：只有浏览器、下载器这类会读系统代理的软件能出去，\n游戏、Steam、命令行、部分软件照样直连。\n\n开了 TUN：装一张虚拟网卡，整台电脑的流量都走加速器，\n游戏也能加速。第一次开需要管理员权限，会弹一次 UAC。\n\n副作用：内核没跑起来的时候会短暂断网，把 TUN 关掉就恢复。\n平时上网用不着它，打游戏卡才需要开。": "TUN off: only apps that read the system proxy (browsers, downloaders) go through the accelerator.\nGames, Steam, the command line and many other apps still connect directly.\n\nTUN on: installs a virtual network card and routes the whole machine through the accelerator,\nso games get accelerated too. The first time needs administrator rights, so expect one UAC prompt.\n\nSide effect: if the core is not running, the network drops briefly. Turn TUN off and it recovers.\nYou do not need it for normal browsing - only when a game lags.",
    # 对话框文案
    "清空全部节点？（订阅链接不会删）": "Clear all nodes? (subscription links are kept)",
    "TUN 模式需要管理员权限，现在以管理员身份重启？": "TUN mode needs administrator rights. Restart as administrator now?",
    "内容里没有可识别的节点": "No recognizable nodes in that content",
    "批量测速会先断开当前连接，继续？": "Speed testing disconnects the current connection first. Continue?",
    "安装包下载完成。\n\n点「是」后程序关闭并自动安装，装完自动打开新版本。": "Package downloaded.\n\nPress Yes to close the app and install automatically. The new version opens when it finishes.",
    # 对话框标题
    "确认": "Confirm",
    "需要管理员": "Administrator required",
    "下载失败": "Download failed",
    "没解析到": "Nothing parsed",
    "需要断开": "Disconnect required",
    "发现新版本": "Update available",
    "安装更新": "Install update",
    "TUN 模式是什么": "What is TUN mode?",
    # 复选框 / 更新失败提示
    "开机自动启动（登录 Windows 后自动运行）": "Launch at sign-in (runs automatically after Windows login)",
    "连不上更新服务器。": "Cannot reach the update server.",
    "现在设置的是「只走 GitHub 直连」。\n网络不好时可以到设置里改成「自动」或「只走加速镜像」。": "The update source is set to \"GitHub direct only\".\nIf the network is bad, switch it to \"Auto\" or \"Mirror only\" in Settings.",
    "现在设置的是「只走加速镜像」，镜像也没连上。\n可以到设置里改成「自动」，让程序也试试直连。": "The update source is set to \"Mirror only\", and the mirror is unreachable too.\nSwitch it to \"Auto\" in Settings so direct GitHub gets tried as well.",
    "先点「智能连接」连上节点，再点检查更新。\n（连上节点后流量走加速器，通常就能访问 GitHub 了）": "Connect a node with Smart Connect first, then check for updates.\n(Once connected, traffic goes through the accelerator and GitHub usually opens.)",
}

JA = {
    "免费节点 · 一键连": "無料ノード · ワンクリック",
    "未连接": "未接続",
    "已连接": "接続済み",
    "连接中": "接続中",
    "出口: -": "出口: -",
    "出口: ": "出口: ",
    "就绪": "待機中",
    "智能连接": "スマート接続",
    "连接选中": "選択を接続",
    "断开": "切断",
    "测延迟": "遅延テスト",
    "测速前50": "上位50の速度測定",
    "清空节点": "ノードをクリア",
    "获取免费节点": "無料ノード取得",
    "粘贴节点": "ノードを貼り付け",
    "导入订阅": "購読をインポート",
    "导入": "インポート",
    "重启": "再起動",
    "检查更新": "更新を確認",
    "检查中…": "確認中…",
    "更新到 ": "更新: ",
    "更新到 v": "更新: v",
    "下载中…": "ダウンロード中…",
    "取消": "キャンセル",
    "确定": "OK",
    "保存": "保存",
    "恢复默认": "既定に戻す",
    "浏览": "参照",
    "开始安装": "インストール開始",
    "完成": "完了",
    "重试": "再試行",
    "打开目录": "フォルダを開く",
    "安装中…": "インストール中…",
    "节点名": "ノード名",
    "协议": "プロトコル",
    "服务器": "サーバー",
    "延迟": "遅延",
    "实测": "実測",
    "系统代理": "システムプロキシ",
    "TUN 全机接管": "TUN モード（全体）",
    "开机自启": "自動起動",
    "设置": "設定",
    "启动": "起動",
    "开机自动启动 (登录 Windows 后自动运行)": "サインイン時に自動起動（Windows ログイン後に実行）",
    "开启后会在登录时静默缩到托盘，不弹窗口": "有効にするとサインイン時にウィンドウを出さずトレイで起動します",
    "关闭窗口时": "ウィンドウを閉じたとき",
    "最小化到托盘": "トレイに最小化",
    "缩进右下角，代理继续工作（推荐）": "右下に隠れ、プロキシは動作を続けます（推奨）",
    "直接退出程序": "アプリを終了",
    "断开连接并关掉系统代理": "接続を切りシステムプロキシを解除します",
    "检查更新 / 下载": "更新 / ダウンロード",
    "自动": "自動",
    "直连和镜像同时试，谁快用谁（推荐）": "GitHub とミラーを同時に試し、速い方を使います（推奨）",
    "只走 GitHub 直连": "GitHub 直連のみ",
    "不碰第三方镜像，网络不好时可能失败": "サードパーティのミラーを使わないため、回線が悪いと失敗します",
    "只走加速镜像": "ミラーのみ",
    "全程走镜像，不直连 GitHub": "常にミラー経由、GitHub へ直接接続しません",
    "界面语言": "言語",
    "改完重启程序生效": "再起動後に反映されます",
    "提示": "お知らせ",
    "先把订阅链接填到输入框里": "先に購読リンクを入力してください",
    "粘贴分享链接 / 订阅内容": "共有リンク / 購読内容を貼り付け",
    "先在列表里选一个节点": "先にリストからノードを選んでください",
    "先连接一个节点再测延迟": "遅延テストの前にノードへ接続してください",
    "还没有节点，先点「获取免费节点」": "ノードがありません。先に「無料ノード取得」を押してください",
    "当前已是最新版本 v": "最新版です — v",
    "重启程序": "再起動",
    "关掉内核和系统代理，然后自动重新打开。当前连接会断，两秒就回来。": "コアとシステムプロキシを停止し、自動で起動し直します。現在の接続は切れますが、2 秒ほどで戻ります。",
    "现在重启？": "今すぐ再起動しますか？",
    "是否下载并安装 v": "v",
    "？": " をダウンロードしてインストールしますか？",
    "下载": "ダウンロード",
    "显示主窗口": "メイン画面を表示",
    "退出 FeiyuAccel": "FeiyuAccel を終了",
    "安装程序": "セットアップ",
    "安装向导": "セットアップ",
    "选择安装位置": "インストール先を選択",
    "免费节点一键连 · sing-box 内核": "無料ノードをワンクリック · sing-box コア",
    "需要约 ": "約 ",
    " MB 磁盘空间 · 内置 ": " MB の空き容量 · ",
    " 个免费节点": " 個の無料ノードを内蔵",
    "准备就绪": "準備完了",
    "创建快捷方式": "ショートカットを作成中",
    "注册卸载信息": "アンインストーラを登録中",
    "安装完成，点右上角关闭或点下面的按钮": "インストール完了。右上を閉じるか、下のボタンを押してください",
    "安装失败：": "インストール失敗: ",
    "安装失败": "インストール失敗",
    "已安装": "インストール済み",
    "卸载器写入失败: ": "アンインストーラの書き込みに失敗: ",
    "释放文件  ": "展開中  ",
    # 长文案：重启说明 / TUN 说明（逐字匹配，含换行）
    "关掉内核和系统代理，然后自动重新打开。当前连接会断，两秒就回来。\n\n下面这些情况重启一下就好：\n· 连上了但网页打不开，别的软件也没网\n· 日志卡着不动，内核假死\n· 节点列表显示不对、点不动\n· 关软件时被强杀，系统代理残留导致全机断网\n· 刚改完设置（TUN、端口），想让它立刻生效\n· 抓完新节点，想让列表重新排一遍\n\n现在重启？": "コアとシステムプロキシを停止して、自動で再起動します。接続は2秒ほど切れます。\n\nこんな時に再起動すれば直ります：\n・接続できたのにページが開かない、他のアプリもネットにつながらない\n・ログが止まったまま、コアが応答しない\n・ノード一覧の表示がおかしい、クリックしても反応しない\n・強制終了されてシステムプロキシが残り、PC全体がネットにつながらない\n・設定（TUN・ポート）を変えたので、すぐ反映したい\n・ノードを取り込み直したので、一覧を並べ直したい\n\n今すぐ再起動しますか？",
    "不开 TUN：只有浏览器、下载器这类会读系统代理的软件能出去，\n游戏、Steam、命令行、部分软件照样直连。\n\n开了 TUN：装一张虚拟网卡，整台电脑的流量都走加速器，\n游戏也能加速。第一次开需要管理员权限，会弹一次 UAC。\n\n副作用：内核没跑起来的时候会短暂断网，把 TUN 关掉就恢复。\n平时上网用不着它，打游戏卡才需要开。": "TUN オフ：システムプロキシを読むソフト（ブラウザ、ダウンローダー）だけが加速されます。\nゲーム、Steam、コマンドライン、一部のソフトは直接接続のままです。\n\nTUN オン：仮想ネットワークカードを作り、PC全体の通信を加速します。\nゲームも加速されます。初回は管理者権限が必要で、UAC が一度出ます。\n\n副作用：コアが起動していないと一時的にネットが切れます。TUN をオフにすれば戻ります。\n普段のネット利用には不要で、ゲームが重いときだけオンにすれば十分です。",
    # 对话框文案
    "清空全部节点？（订阅链接不会删）": "すべてのノードを削除しますか？（購読リンクは残ります）",
    "TUN 模式需要管理员权限，现在以管理员身份重启？": "TUN モードには管理者権限が必要です。今すぐ管理者として再起動しますか？",
    "内容里没有可识别的节点": "認識できるノードが見つかりません",
    "批量测速会先断开当前连接，继续？": "速度測定の前に現在の接続を切断します。続行しますか？",
    "安装包下载完成。\n\n点「是」后程序关闭并自动安装，装完自动打开新版本。": "ダウンロードが完了しました。\n\n「はい」を押すとアプリを閉じて自動インストールします。完了後に新しいバージョンが開きます。",
    # 对话框标题
    "确认": "確認",
    "需要管理员": "管理者権限が必要",
    "下载失败": "ダウンロード失敗",
    "没解析到": "解析できません",
    "需要断开": "切断が必要",
    "发现新版本": "新しいバージョン",
    "安装更新": "アップデートを適用",
    "TUN 模式是什么": "TUN モードとは",
    # 复选框 / 更新失败提示
    "开机自动启动（登录 Windows 后自动运行）": "ログイン時に自動起動（Windows ログイン後に自動で実行）",
    "连不上更新服务器。": "アップデートサーバーに接続できません。",
    "现在设置的是「只走 GitHub 直连」。\n网络不好时可以到设置里改成「自动」或「只走加速镜像」。": "更新元が「GitHub 直接接続のみ」になっています。\n回線が不安定なときは設定で「自動」または「ミラーのみ」に変えてください。",
    "现在设置的是「只走加速镜像」，镜像也没连上。\n可以到设置里改成「自动」，让程序也试试直连。": "更新元が「ミラーのみ」になっていて、そのミラーにも繋がりません。\n設定で「自動」に変えると、GitHub 直接接続も試します。",
    "先点「智能连接」连上节点，再点检查更新。\n（连上节点后流量走加速器，通常就能访问 GitHub 了）": "先に「スマート接続」でノードに接続してから、更新を確認してください。\n（接続後は通信が加速器を通るので、通常 GitHub に繋がります）",
}

TW = {
    "免费节点 · 一键连": "免費節點 · 一鍵連",
    "未连接": "未連線",
    "已连接": "已連線",
    "连接中": "連線中",
    "出口: -": "出口: -",
    "出口: ": "出口: ",
    "就绪": "就緒",
    "智能连接": "智慧連線",
    "连接选中": "連線選取項",
    "断开": "中斷",
    "测延迟": "測延遲",
    "测速前50": "測速前 50",
    "清空节点": "清空節點",
    "获取免费节点": "取得免費節點",
    "粘贴节点": "貼上節點",
    "导入订阅": "匯入訂閱",
    "导入": "匯入",
    "重启": "重新啟動",
    "检查更新": "檢查更新",
    "检查中…": "檢查中…",
    "更新到 ": "更新至 ",
    "更新到 v": "更新至 v",
    "下载中…": "下載中…",
    "取消": "取消",
    "确定": "確定",
    "保存": "儲存",
    "恢复默认": "還原預設值",
    "浏览": "瀏覽",
    "开始安装": "開始安裝",
    "完成": "完成",
    "重试": "重試",
    "打开目录": "開啟資料夾",
    "安装中…": "安裝中…",
    "节点名": "節點名稱",
    "协议": "通訊協定",
    "服务器": "伺服器",
    "延迟": "延遲",
    "实测": "實測",
    "系统代理": "系統代理",
    "TUN 全机接管": "TUN 模式（全機接管）",
    "开机自启": "開機自動啟動",
    "设置": "設定",
    "启动": "啟動",
    "开机自动启动 (登录 Windows 后自动运行)": "開機自動啟動（登入 Windows 後自動執行）",
    "开启后会在登录时静默缩到托盘，不弹窗口": "開啟後會在登入時靜默縮到系統匣，不彈出視窗",
    "关闭窗口时": "關閉視窗時",
    "最小化到托盘": "最小化到系統匣",
    "缩进右下角，代理继续工作（推荐）": "縮到右下角，代理繼續運作（建議）",
    "直接退出程序": "直接結束程式",
    "断开连接并关掉系统代理": "中斷連線並關閉系統代理",
    "检查更新 / 下载": "檢查更新 / 下載",
    "自动": "自動",
    "直连和镜像同时试，谁快用谁（推荐）": "直連與鏡像同時嘗試，取較快者（建議）",
    "只走 GitHub 直连": "只走 GitHub 直連",
    "不碰第三方镜像，网络不好时可能失败": "不使用第三方鏡像，網路不佳時可能失敗",
    "只走加速镜像": "只走加速鏡像",
    "全程走镜像，不直连 GitHub": "全程走鏡像，不直連 GitHub",
    "界面语言": "介面語言",
    "改完重启程序生效": "變更後重新啟動程式生效",
    "提示": "提示",
    "先把订阅链接填到输入框里": "請先將訂閱連結填入輸入框",
    "粘贴分享链接 / 订阅内容": "貼上分享連結 / 訂閱內容",
    "先在列表里选一个节点": "請先在清單中選一個節點",
    "先连接一个节点再测延迟": "請先連線一個節點再測延遲",
    "还没有节点，先点「获取免费节点」": "尚無節點，請先點「取得免費節點」",
    "当前已是最新版本 v": "目前為最新版本 v",
    "重启程序": "重新啟動程式",
    "关掉内核和系统代理，然后自动重新打开。当前连接会断，两秒就回来。": "關閉核心與系統代理，然後自動重新開啟。目前連線會中斷，兩秒後恢復。",
    "现在重启？": "現在重新啟動？",
    "是否下载并安装 v": "是否下載並安裝 v",
    "？": "？",
    "下载": "下載",
    "显示主窗口": "顯示主視窗",
    "退出 FeiyuAccel": "結束 FeiyuAccel",
    "安装程序": "安裝程式",
    "安装向导": "安裝精靈",
    "选择安装位置": "選擇安裝位置",
    "免费节点一键连 · sing-box 内核": "免費節點一鍵連 · sing-box 核心",
    "需要约 ": "需要約 ",
    " MB 磁盘空间 · 内置 ": " MB 磁碟空間 · 內含 ",
    " 个免费节点": " 個免費節點",
    "准备就绪": "準備就緒",
    "创建快捷方式": "建立捷徑",
    "注册卸载信息": "登錄解除安裝資訊",
    "安装完成，点右上角关闭或点下面的按钮": "安裝完成，請關閉右上角或點下方按鈕",
    "安装失败：": "安裝失敗：",
    "安装失败": "安裝失敗",
    "已安装": "已安裝",
    "卸载器写入失败: ": "解除安裝程式寫入失敗: ",
    "释放文件  ": "釋放檔案  ",
    # 长文案：重启说明 / TUN 说明（逐字匹配，含换行）
    "关掉内核和系统代理，然后自动重新打开。当前连接会断，两秒就回来。\n\n下面这些情况重启一下就好：\n· 连上了但网页打不开，别的软件也没网\n· 日志卡着不动，内核假死\n· 节点列表显示不对、点不动\n· 关软件时被强杀，系统代理残留导致全机断网\n· 刚改完设置（TUN、端口），想让它立刻生效\n· 抓完新节点，想让列表重新排一遍\n\n现在重启？": "關掉核心和系統代理，然後自動重新打開。目前連線會中斷，兩秒就回來。\n\n下面這些情況重新啟動一下就好：\n· 連上了但網頁打不開，別的軟體也沒網路\n· 日誌卡著不動，核心假死\n· 節點清單顯示不對、點不動\n· 關軟體時被強制結束，系統代理殘留導致整台電腦斷網\n· 剛改完設定（TUN、連接埠），想讓它立刻生效\n· 抓完新節點，想讓清單重新排一遍\n\n現在重新啟動？",
    "不开 TUN：只有浏览器、下载器这类会读系统代理的软件能出去，\n游戏、Steam、命令行、部分软件照样直连。\n\n开了 TUN：装一张虚拟网卡，整台电脑的流量都走加速器，\n游戏也能加速。第一次开需要管理员权限，会弹一次 UAC。\n\n副作用：内核没跑起来的时候会短暂断网，把 TUN 关掉就恢复。\n平时上网用不着它，打游戏卡才需要开。": "不開 TUN：只有瀏覽器、下載器這類會讀系統代理的軟體能出去，\n遊戲、Steam、命令列、部分軟體照樣直連。\n\n開了 TUN：裝一張虛擬網卡，整台電腦的流量都走加速器，\n遊戲也能加速。第一次開需要管理員權限，會彈一次 UAC。\n\n副作用：核心沒跑起來的時候會短暫斷網，把 TUN 關掉就恢復。\n平時上網用著不著它，打遊戲卡才需要開。",
    # 对话框文案
    "清空全部节点？（订阅链接不会删）": "清空全部節點？（訂閱連結不會刪）",
    "TUN 模式需要管理员权限，现在以管理员身份重启？": "TUN 模式需要管理員權限，現在以管理員身分重新啟動？",
    "内容里没有可识别的节点": "內容裡沒有可辨識的節點",
    "批量测速会先断开当前连接，继续？": "批次測速會先中斷目前連線，繼續？",
    "安装包下载完成。\n\n点「是」后程序关闭并自动安装，装完自动打开新版本。": "安裝包下載完成。\n\n點「是」後程式關閉並自動安裝，裝完自動開啟新版本。",
    # 对话框标题
    "确认": "確認",
    "需要管理员": "需要管理員",
    "下载失败": "下載失敗",
    "没解析到": "沒有解析到",
    "需要断开": "需要中斷",
    "发现新版本": "發現新版本",
    "安装更新": "安裝更新",
    "TUN 模式是什么": "TUN 模式是什麼",
    # 复选框 / 更新失败提示
    "开机自动启动（登录 Windows 后自动运行）": "開機自動啟動（登入 Windows 後自動執行）",
    "连不上更新服务器。": "連不上更新伺服器。",
    "现在设置的是「只走 GitHub 直连」。\n网络不好时可以到设置里改成「自动」或「只走加速镜像」。": "目前設定是「只走 GitHub 直連」。\n網路不好時可以到設定裡改成「自動」或「只走加速鏡像」。",
    "现在设置的是「只走加速镜像」，镜像也没连上。\n可以到设置里改成「自动」，让程序也试试直连。": "目前設定是「只走加速鏡像」，鏡像也沒連上。\n可以到設定裡改成「自動」，讓程式也試試直連。",
    "先点「智能连接」连上节点，再点检查更新。\n（连上节点后流量走加速器，通常就能访问 GitHub 了）": "先點「智慧連線」連上節點，再點檢查更新。\n（連上節點後流量走加速器，通常就能存取 GitHub 了）",
}

LANGS = {"en": EN, "ja": JA, "zh_TW": TW}

_LANG = DEFAULT


def T(s):
    """把中文原文换成当前语言的文本；没翻的原样返回。"""
    if _LANG == DEFAULT:
        return s
    table = LANGS.get(_LANG)
    if not table:
        return s
    return table.get(s, s)


def Tf(s, *a, **kw):
    """带格式参数：Tf("还有 {n} 个", n=3)。"""
    out = T(s)
    try:
        return out.format(*a, **kw)
    except Exception:
        return out


def set_lang(code):
    global _LANG
    _LANG = code if (code in LANGS or code == DEFAULT) else DEFAULT


def get_lang():
    return _LANG


def detect():
    """跟系统走：中文分简繁，日文认 ja，其余英文。"""
    try:
        tag = (locale.getdefaultlocale()[0] or "").lower()
    except Exception:
        tag = ""
    if not tag:
        try:
            import os
            tag = (os.environ.get("LANG") or "").lower()
        except Exception:
            tag = ""
    if tag.startswith("zh"):
        if any(x in tag for x in ("tw", "hk", "hant", "mo")):
            return "zh_TW"
        return "zh_CN"
    if tag.startswith("ja"):
        return "ja"
    if tag.startswith("en"):
        return "en"
    return DEFAULT
