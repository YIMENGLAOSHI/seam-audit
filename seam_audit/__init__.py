"""seam-audit — 通用接缝审计器。

把 Score Universal IR 的"气口工程"从乐谱泛化到任意分块生成产物：
长文本、代码、剧本、分镜、乐谱……凡是"分块生成再拼接"的地方，
都可能有生成器丢线重起的接缝。本包只做一件事：把接缝变成可数的判据。

规则即数据；判定器与生成器分离；每次返工固化成一条判据。
"""

__version__ = "0.2.0"
__all__ = ["ir", "judge", "adapters", "report", "cli", "blocks", "capsule_bridge"]
