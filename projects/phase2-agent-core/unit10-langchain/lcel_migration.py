"""
Phase 2 / Unit 10 — 概念映射演示（lcel_migration.py）
=====================================================
教学轨道：概念轨

这个脚本的唯一目标：
    把 Phase 1 的手写逻辑和 LangChain 框架概念一一对照，
    让学生看清楚"我已经会的东西，在框架里叫什么"。

为什么故意不 import langchain？
    因为这一步只需要建立认知映射，不需要框架就绪。
    如果把 import langchain 夹在概念说明里，
    学生的注意力会被"框架安装版本兼容"拉走，而不是聚焦在映射关系上。

唯一职责：
    作为概念映射演示的入口 — 调 unit10_shared 完成所有逻辑。
"""

from __future__ import annotations

import sys
from pathlib import Path

# 把 Unit 10 目录加入 sys.path，使 unit10_shared 可被 import
_UNIT10_DIR = Path(__file__).resolve().parent
if str(_UNIT10_DIR) not in sys.path:
    sys.path.insert(0, str(_UNIT10_DIR))

from unit10_shared import (
    build_chain_debug_view,
    lcel_mapping_table,
    load_prompt_cases,
    render_debug_snapshot,
    render_handwritten_prompt,
    render_lcel_prompt_equivalent,
    render_mapping_table,
)


def run_demo() -> None:
    """
    概念映射演示入口。

    运行步骤：
        1. 打印映射表：Phase 1 手写版 -> LangChain 框架版
        2. 对每个 prompt case 打印：手写 prompt + LCEL 等价代码 + 链路各阶段
    """
    print("Unit 10 / 概念轨：Phase 1 手写版 -> LangChain 框架版")
    print("=" * 60)

    # 打印映射表
    print()
    for line in render_mapping_table():
        print(line)

    # 对每个 prompt case 展示完整链路视图
    print("【Prompt 案例 + LCEL 链路展示】")
    for case in load_prompt_cases():
        view = build_chain_debug_view(case)
        print("-" * 60)
        for line in render_debug_snapshot(view):
            print(line)
        print()
        print("── LangChain 等价写法（概念演示）──")
        print(render_lcel_prompt_equivalent(case))


if __name__ == "__main__":
    run_demo()
