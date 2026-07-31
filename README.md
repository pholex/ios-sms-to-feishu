# iOS 短信转发到飞书

收到短信时，iPhone 通过「快捷指令 + 自动化」把短信以消息卡片形式转发到飞书群。

卡片内容：蓝色标题「📩 iPhone 短信」+ 发件人 / 收件人号码 + 短信正文（正文按纯文本渲染，不会被误解析成 markdown）。

## 原理

`build-sms-shortcut.py` 直接生成快捷指令的 plist 源码：单个「获取 URL 内容」动作，把飞书卡片 JSON POST 到群机器人 webhook，短信的 `Sender` / `Recipients` / `Content` 属性以变量形式嵌入卡片。签名后即可导入 iPhone。

## 直接使用（无需 Mac）

从 [Releases](https://github.com/pholex/ios-sms-to-feishu/releases) 下载已签名的 `SMS-Feishu.shortcut`，通过 AirDrop / 文件 App 发到 iPhone 点开导入：

1. 导入时会弹框「请粘贴你的飞书群机器人 webhook 地址」，粘贴你自己的 webhook 即可；
2. 如果没有弹框（个别 iOS 版本可能跳过导入问题），打开快捷指令编辑界面，把「获取 URL 内容」动作里的占位地址 `…/hook/REPLACE-WITH-YOUR-WEBHOOK` 替换成你的 webhook。

然后按下文[「iPhone 侧设置自动化」](#iphone-侧设置自动化)配置即可。

## 从源码构建

前提：macOS（需要系统自带的 `shortcuts` 命令行工具做签名）、一个飞书群机器人 webhook。

```bash
# 1. 配置 webhook（.env 已 gitignore，不会入库）
cp .env.example .env   # 填入 FEISHU_WEBHOOK_URL

# 2. 生成并签名
python3 build-sms-shortcut.py
cp sms-webhook.plist sms-webhook.shortcut   # sign 要求扩展名必须是 .shortcut
shortcuts sign --mode anyone --input sms-webhook.shortcut --output SMS-Feishu.shortcut
rm sms-webhook.shortcut
```

把 `SMS-Feishu.shortcut` 通过 AirDrop / 文件共享发到 iPhone，点开导入。

也可以生成分发版（不含真实 webhook，导入时弹框询问）：`python3 build-sms-shortcut.py --dist`，产物为 `sms-webhook-dist.plist`，签名步骤同上。

### iPhone 侧设置自动化

快捷指令 App → 自动化 → 新建自动化 → **信息**：

1. 触发条件按需设置（留空则所有短信都触发）；
2. 选择「立即运行」（关闭运行前询问）；
3. 动作选择运行导入的 `SMS-Feishu` 快捷指令。

## 注意

- 群机器人的安全设置**不要开「签名校验」**：飞书签名需要发送时用当前时间实时计算 HMAC-SHA256，快捷指令没有 HMAC 能力，算不出来。建议用「自定义关键词」代替（填卡片标题里有的词，如 `iPhone 短信`）。
- `shortcuts sign` 的输入文件扩展名必须是 `.shortcut`，否则报错。
- plist 里字典项的 `WFItemType` 枚举：0=文本 1=字典 2=数组 3=数字 4=布尔（来源：WorkflowKit 反编译）。
