#!/usr/bin/env python3
"""生成「iOS 短信 -> 飞书群机器人」快捷指令的 plist 源码。

webhook 地址从 .env 的 FEISHU_WEBHOOK_URL 读取 (环境变量优先)，
首次使用: cp .env.example .env 并填入自己的 webhook。

用法 (在本目录下执行):
    python3 build-sms-shortcut.py
    cp sms-webhook.plist sms-webhook.shortcut
    shortcuts sign --mode anyone --input sms-webhook.shortcut --output SMS-Feishu.shortcut
    rm sms-webhook.shortcut

分发版 (不读 .env, webhook 用占位地址, 导入时弹框询问真实地址):
    python3 build-sms-shortcut.py --dist    # 生成 sms-webhook-dist.plist

注意: shortcuts sign 要求输入文件扩展名必须是 .shortcut。
"""
import argparse
import os
import plistlib
import pathlib

HERE = pathlib.Path(__file__).resolve().parent

PLACEHOLDER_URL = (
    "https://open.feishu.cn/open-apis/bot/v2/hook/REPLACE-WITH-YOUR-WEBHOOK"
)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--dist",
    action="store_true",
    help="生成分发版: webhook 用占位地址, 并附带导入问题让用户填真实地址",
)
args = parser.parse_args()


def load_dotenv(path):
    """极简 .env 解析: KEY=VALUE，支持 # 注释与可选引号。已存在的环境变量不覆盖。"""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'\"")
        if key and key not in os.environ:
            os.environ[key] = value


if args.dist:
    WEBHOOK_URL = PLACEHOLDER_URL
else:
    load_dotenv(HERE / ".env")
    WEBHOOK_URL = os.environ.get("FEISHU_WEBHOOK_URL", "").strip()
    if not WEBHOOK_URL:
        raise SystemExit(
            "缺少 FEISHU_WEBHOOK_URL。请执行 cp .env.example .env 并填入飞书群机器人 webhook，"
            "或通过环境变量传入。"
        )

# 文本模板: ("lit", 字面文本) 或 ("prop", 消息对象的属性名)
# 属性名取自「信息」自动化传入的 Message 对象, 常见为 Sender / Content
OBJ_REPLACEMENT = "\ufffc"  # Shortcuts 用 U+FFFC 占位一个变量


def plain_text(s):
    return {"WFSerializationType": "WFTextTokenString", "Value": {"string": s}}


def token_text(template):
    """把模板编译成带 attachmentsByRange 的 WFTextTokenString, 偏移量自动算。"""
    buf = ""
    attachments = {}
    for kind, val in template:
        if kind == "lit":
            buf += val
            continue
        # UTF-16 偏移量 = Python str 索引 (BMP 字符均为 1 单元)
        attachments["{%d, 1}" % len(buf)] = {
            "Type": "ExtensionInput",
            "Aggrandizements": [
                {
                    "Type": "WFPropertyVariableAggrandizement",
                    "PropertyName": val,
                }
            ],
        }
        buf += OBJ_REPLACEMENT
    return {
        "WFSerializationType": "WFTextTokenString",
        "Value": {"string": buf, "attachmentsByRange": attachments},
    }


def dict_field(items):
    return {
        "WFSerializationType": "WFDictionaryFieldValue",
        "Value": {"WFDictionaryFieldValueItems": items},
    }


def str_item(key, value_token):
    return {"WFItemType": 0, "WFKey": plain_text(key), "WFValue": value_token}


# WFItemType: 0=文本 1=字典 2=数组 3=数字 4=布尔 (来源: WorkflowKit
# WFPropertyListParameterValue.defaultStateForValueType 反编译)
def dict_item(key, inner_items):
    return {"WFItemType": 1, "WFKey": plain_text(key), "WFValue": dict_field(inner_items)}


def array_item(key, elements):
    return {
        "WFItemType": 2,
        "WFKey": plain_text(key),
        "WFValue": {"WFSerializationType": "WFArrayParameterState", "Value": elements},
    }


def array_dict(inner_items):
    """数组元素本身是字典时的写法 (无 WFKey)。"""
    return {"WFItemType": 1, "WFValue": dict_field(inner_items)}


# 飞书消息卡片 (经典卡片 v1): header + 发件人 + 分割线 + 正文
card = [
    dict_item(
        "header",
        [
            str_item("template", plain_text("blue")),
            dict_item(
                "title",
                [
                    str_item("tag", plain_text("plain_text")),
                    str_item("content", plain_text("📩 iPhone 短信")),
                ],
            ),
        ],
    ),
    array_item(
        "elements",
        [
            array_dict(
                [
                    str_item("tag", plain_text("div")),
                    dict_item(
                        "text",
                        [
                            str_item("tag", plain_text("lark_md")),
                            str_item(
                                "content",
                                token_text(
                                    [
                                        ("lit", "**发件人：**"),
                                        ("prop", "Sender"),
                                        ("lit", "\n**收件人：**"),
                                        ("prop", "Recipients"),
                                    ]
                                ),
                            ),
                        ],
                    ),
                ]
            ),
            array_dict([str_item("tag", plain_text("hr"))]),
            array_dict(
                [
                    str_item("tag", plain_text("div")),
                    dict_item(
                        "text",
                        [
                            # 正文用 plain_text, 避免短信内容被误当 markdown 渲染
                            str_item("tag", plain_text("plain_text")),
                            str_item("content", token_text([("prop", "Content")])),
                        ],
                    ),
                ]
            ),
        ],
    ),
]

body = dict_field(
    [
        str_item("msg_type", plain_text("interactive")),
        dict_item("card", card),
    ]
)

# 分发版: 导入时 iOS 弹框询问 webhook, 填入第一个动作的 WFURL 参数
import_questions = []
if args.dist:
    import_questions = [
        {
            "ParameterKey": "WFURL",
            "Category": "Parameter",
            "ActionIndex": 0,
            "Text": "请粘贴你的飞书群机器人 webhook 地址",
            "DefaultValue": PLACEHOLDER_URL,
        }
    ]

workflow = {
    "WFWorkflowClientVersion": "1200",
    "WFWorkflowIcon": {
        "WFWorkflowIconStartColor": 431817727,
        "WFWorkflowIconGlyphNumber": 59845,
    },
    "WFWorkflowImportQuestions": import_questions,
    "WFWorkflowTypes": ["NCWidget", "WatchKit"],
    "WFWorkflowInputContentItemClasses": [
        "WFStringContentItem",
        "WFRichTextContentItem",
        "WFContentItem",
    ],
    "WFWorkflowActions": [
        {
            "WFWorkflowActionIdentifier": "is.workflow.actions.downloadurl",
            "WFWorkflowActionParameters": {
                "WFURL": WEBHOOK_URL,
                "WFHTTPMethod": "POST",
                "WFHTTPBodyType": "JSON",
                "WFJSONValues": body,
            },
        }
    ],
}

out = HERE / ("sms-webhook-dist.plist" if args.dist else "sms-webhook.plist")
out.write_bytes(plistlib.dumps(workflow, fmt=plistlib.FMT_XML))
print("wrote", out)
