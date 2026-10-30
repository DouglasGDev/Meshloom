import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from meshloom_addon import tools

failures = []


def check(label, condition, detail=""):
    print(("PASS" if condition else "FAIL"), label, detail)
    if not condition:
        failures.append(label)


print("branch:", bpy.app.version_string)

done = tools.tool_update_plan(
    {"items": [{"id": "a", "title": "Cadeira", "status": "done", "stage": "done"}]}
)
check("stage done vira validate", done["data"]["items"][0]["stage"] == "validate")
check("resumo avisa o ajuste", "ajustado" in done["summary"], done["summary"])

pt = tools.tool_update_plan(
    {"items": [{"id": "b", "title": "Modelar", "status": "in_progress", "stage": "Modelagem"}]}
)
check("apelido em português vira refine", pt["data"]["items"][0]["stage"] == "refine")

unknown = tools.tool_update_plan(
    {"items": [{"id": "c", "title": "Final", "status": "done", "stage": "xyz"}]}
)
check("stage desconhecido cai em validate quando done", unknown["data"]["items"][0]["stage"] == "validate")

try:
    tools.tool_update_plan(
        {
            "items": [
                {"id": "d", "title": "Um", "status": "done", "stage": "validate"},
                {"id": "e", "title": "Dois", "status": "pending", "stage": "refine"},
            ]
        }
    )
    check("plano sem in_progress é rejeitado", False)
except tools.ToolError as error:
    check("plano sem in_progress é rejeitado", error.code == "INVALID_PARAM")

synonyms = tools.tool_update_plan(
    {
        "items": [
            {"id": 1, "title": "Piso", "status": "Completed", "stage": "Blockout"},
            {"id": 2, "title": "Torre", "status": "done"},
            {"id": 3, "title": "Física", "status": "done", "note": "ok"},
        ]
    }
)
check(
    "status completed vira done",
    all(item["status"] == "done" for item in synonyms["data"]["items"]),
)
check("id numérico vira texto", synonyms["data"]["items"][0]["id"] == "1")
check(
    "stage ausente é preenchido",
    all(item["stage"] in tools.STAGES for item in synonyms["data"]["items"]),
)
check("resumo lista os ajustes", "ajustado" in synonyms["summary"], synonyms["summary"])

print("RESULT", "PASS" if not failures else "FAIL", failures)
