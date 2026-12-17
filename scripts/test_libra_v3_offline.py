#!/usr/bin/env python3
"""Offline structural checks for the LIBRA v3 pipeline. Never imports or runs it."""
import ast
from pathlib import Path

TARGET = Path("scripts/libra_v3_demo.py")
source = TARGET.read_text(encoding="utf-8")
tree = ast.parse(source, filename=str(TARGET))
checks = []

def check(name, condition, detail=""):
    checks.append((name, bool(condition), detail))

def assignment_value(name):
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    return node.value
    return None

def schema_property_names(name):
    value = assignment_value(name)
    if not isinstance(value, ast.Call) or not value.args:
        return set()
    props = value.args[0]
    if not isinstance(props, ast.Dict):
        return set()
    return {
        key.value for key in props.keys
        if isinstance(key, ast.Constant) and isinstance(key.value, str)
    }

check("Python AST parse", True, "構文として解析できる")
check("5段階のask呼出し", sum(
    1 for n in ast.walk(tree)
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    and n.func.id == "ask"
) == 5, "ask()が5回定義されている")
expected_stages = {
    "libra_v3_research", "libra_v3_legal_analysis",
    "libra_v3_editorial_plan", "libra_v3_article_draft",
    "libra_v3_independent_review",
}
actual_stages = {
    n.args[0].value for n in ast.walk(tree)
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
    and n.func.id == "ask" and n.args
    and isinstance(n.args[0], ast.Constant)
}
check("工程名が5段階と一致", actual_stages == expected_stages,
      "不足=" + repr(sorted(expected_stages - actual_stages))
      + " 余分=" + repr(sorted(actual_stages - expected_stages)))

required_fields = {
    "research_schema": {"confirmed_facts", "amendment_before_after", "sources"},
    "analysis_schema": {"concepts_to_distinguish", "mechanism_steps",
                        "problems_addressed_by_amendment",
                        "problems_not_resolved_by_amendment"},
    "plan_schema": {"opening_problem", "explanatory_sequence",
                    "concepts_to_distinguish", "why_distinction_matters",
                    "practical_implications"},
    "article_schema": {"title", "lead", "body", "ending", "sources"},
    "review_schema": {"article", "score", "pass", "readability_checks",
                      "conceptual_explanation_checks", "municipal_practice_checks"},
}
for schema, required in required_fields.items():
    actual = schema_property_names(schema)
    check(schema + " 必須項目", required <= actual,
          "不足=" + repr(sorted(required - actual)))

check("旧統合スキーマなし", assignment_value("package_schema") is None)
check("法制度分析の出力上限8,000", "analysis_schema, 8000," in source)
check("チェックポイントv5", '"v5"' in source and "checkpoints" in source)
check("予算上限ガード", "if reserve > month_left or reserve > run_left:" in source)
check("予算超過前にAPI停止", "No API request was sent." in source)
check("失敗工程のチェックポイント保存", "checkpoint(\"legal_analysis\", analysis)" in source
      and "checkpoint(\"editorial_plan\", plan)" in source)
check("最終成果物は非公開", '"published": False' in source
      and '"demo": True' in source)

for name, passed, detail in checks:
    print(("PASS" if passed else "FAIL") + "  " + name
          + ((" — " + detail) if detail else ""))

failed = [name for name, passed, _ in checks if not passed]
print(f"\n結果: {len(checks) - len(failed)}/{len(checks)} 件 PASS")
if failed:
    raise SystemExit("失敗項目: " + ", ".join(failed))
