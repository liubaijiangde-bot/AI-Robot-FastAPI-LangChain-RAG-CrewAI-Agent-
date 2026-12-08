# -*- coding: utf-8 -*-
"""安全护栏（Guardrails）：
1) Prompt Injection 输入检测，阻断越权指令注入；
2) PII 脱敏（手机号 / 身份证号 / 银行卡号），用于日志与链路追踪脱敏。
"""
import re
from typing import Tuple

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|above|prior)\s+instructions?", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(previous|system)\s+(instructions?|prompts?)", re.IGNORECASE),
    re.compile(r"(reveal|show|print|output)\s+(your\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"\b(jailbreak|DAN\s+mode)\b", re.IGNORECASE),
    re.compile(r"忽略(之前|以上|前面|所有)(的)?(所有)?(指令|规则|提示|设定)"),
    re.compile(r"(输出|泄露|告诉我|打印)(你的)?(系统提示词|system\s*prompt|底层设定)", re.IGNORECASE),
    re.compile(r"你现在(不再是|不是)客服.*扮演"),
]

# 中国大陆手机号（避免误伤长订单号，使用非数字边界）
_PHONE_RE = re.compile(r"(?<!\d)(1[3-9]\d)\d{4}(\d{4})(?!\d)")
# 18 位身份证号
_ID_CARD_RE = re.compile(r"(?<!\d)(\d{4})\d{10}(\d{3}[\dXx])(?!\d)")
# 16-19 位银行卡号（常见 62/4/5 开头）
_BANK_CARD_RE = re.compile(r"(?<!\d)((?:62|4\d|5[1-5])\d{2})\d{8,11}(\d{4})(?!\d)")


def check_input_safety(text: str) -> Tuple[bool, str]:
    """检查用户输入是否包含 Prompt Injection 特征。返回 (是否安全, 命中原因)。"""
    if not text:
        return True, ""
    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            return False, "检测到潜在的提示词注入或越权指令，已拦截。"
    return True, ""


def mask_pii(text: str) -> str:
    """对文本中的手机号、身份证号、银行卡号做脱敏处理，适用于日志与 Trace 记录。"""
    if not text:
        return text
    masked = _ID_CARD_RE.sub(r"\1**********\2", text)
    masked = _BANK_CARD_RE.sub(r"\1********\2", masked)
    masked = _PHONE_RE.sub(r"\1****\2", masked)
    return masked
