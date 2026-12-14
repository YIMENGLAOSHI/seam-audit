"""领域适配器：把原始产物转成统一接缝 IR。

每个适配器负责两件领域相关的事：
  1. 切出生成单位（units）并抽取信号轨迹（tracks）
  2. 识别「认领」标记（marks）：收束 / 续接 / 结构声明

判定器不参与这两件事 —— 这就是生成与判定分离。
"""
from . import text, code, music, article

ADAPTERS = {
    "text": text,
    "code": code,
    "music": music,
    "article": article,
}


def get(name: str):
    if name not in ADAPTERS:
        raise ValueError(f"未知适配器 {name}；可选：{', '.join(ADAPTERS)}")
    return ADAPTERS[name]
