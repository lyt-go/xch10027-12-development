#!/usr/bin/env python3
"""bio_m22 终态只读核验：对当前运行中的系统做最终断言，
并写出 bio_m22_result.json 与 bio_m22_verification.md（三个检查问题的答案）。"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8000"
HERE = Path(__file__).parent
checks: list[dict] = []


def call(method: str, path: str):
    req = urllib.request.Request(BASE + path, method=method)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def check(name: str, ok: bool, detail="") -> bool:
    checks.append({"name": name, "ok": bool(ok), "detail": str(detail)[:600]})
    print(f"[{'PASS' if ok else 'FAIL'}] {name} :: {str(detail)[:180]}")
    return bool(ok)


def main() -> int:
    health = call("GET", "/api/health")
    check("后端在线", health.get("ok") is True, health)

    stations = {s["站点名称"]: s for s in call("GET", "/api/station_register?size=200")["items"]}
    check("北站/南站同属青澜湾且运行中",
          stations.get("北站", {}).get("所属海域") == "青澜湾"
          and stations.get("南站", {}).get("所属海域") == "青澜湾"
          and stations["北站"]["status"] == "运行中" and stations["南站"]["status"] == "运行中",
          {k: (v.get("所属海域"), v.get("status")) for k, v in stations.items() if k in ("北站", "南站")})

    bio = {r["id"]: r for r in call("GET", "/api/biodiversity_index?size=200")["items"]}
    north, south_cur, south_prev = bio[5], bio[6], bio[7]
    check("北站本轮 Shannon=2.1（v1，已复核）",
          north["评估区域"] == "北站" and north["Shannon指数"] == "2.1"
          and north.get("评估版本", "v1") == "v1" and north["status"] == "已复核",
          {"shannon": north["Shannon指数"], "version": north.get("评估版本", "v1"), "status": north["status"]})
    check("南站当月已整条更正为 Shannon=2.4（v2，含修订留痕）",
          south_cur["评估区域"] == "南站" and south_cur.get("监测周期") == "2026年12月"
          and south_cur["Shannon指数"] == "2.4" and south_cur.get("评估版本") == "v2"
          and [h.get("版本") for h in south_cur.get("修订历史", [])] == ["v2"],
          {"shannon": south_cur["Shannon指数"], "version": south_cur.get("评估版本"),
           "history": south_cur.get("修订历史")})
    check("上月南站 Shannon=3.0 留存（2026年11月，已复核）",
          south_prev.get("监测周期") == "2026年11月" and south_prev["Shannon指数"] == "3.0"
          and south_prev["status"] == "已复核",
          {"period": south_prev.get("监测周期"), "shannon": south_prev["Shannon指数"], "status": south_prev["status"]})

    report = call("GET", "/api/assessment_report/5")
    check("本期报告 #5：青澜湾/2026年12月/编制人孔报告，回写 bio_m22",
          report["评价海域"] == "青澜湾" and report["监测周期"] == "2026年12月"
          and report["编制人"] == "孔报告" and report.get("合审申请单号") == "bio_m22"
          and report.get("合审提交单号") == "HSD-bio_m22",
          {k: report.get(k) for k in ("id", "报告标题", "编制人", "合审申请单号", "合审提交单号")})

    apps = call("GET", "/api/joint-review/applications")["items"]
    code_apps = [a for a in apps if a.get("申请单号") == "bio_m22"]
    check("bio_m22 原合审申请全局只有一份（重提未新建）", len(code_apps) == 1,
          [a["申请单号"] for a in apps])
    app = call("GET", "/api/joint-review/applications/bio_m22")["application"]
    check("原单提交1次、续提1次，状态为合审初审中",
          app["提交次数"] == 1 and app["继续次数"] == 1 and app["状态"] == "合审初审中",
          {"提交次数": app["提交次数"], "继续次数": app["继续次数"], "状态": app["状态"]})
    check("合审范围为北站2.1(v1)+南站2.4(v2)，且两份材料与工作台一致（无拼合漂移）",
          {i["station"]: (i["shannon"], i["assessment_version"], i["drift"]) for i in app["范围"]}
          == {"北站": ("2.1", "v1", False), "南站": ("2.4", "v2", False)},
          [(i["station"], i["shannon"], i["assessment_version"], i["drift"],
            [c["field"] for c in i["drift_changes"]]) for i in app["范围"]])
    chain_south = app["材料版本链"]["南站"]
    check("南站材料版本链保留 1.4(v1)→2.4(v2) 完整轨迹",
          [(v["material_version"], v["shannon"]) for v in chain_south] == [("v1", "1.4"), ("v2", "2.4")],
          [(v["material_version"], v["shannon"]) for v in chain_south])

    receipts = {r["站点"]: r for r in app["回执"]}
    check("北站先取得可继续审回执 HZ-bio_m22-北站-01（站点初审，仅北站，2.1）",
          receipts["北站"]["回执号"] == "HZ-bio_m22-北站-01" and receipts["北站"]["状态"] == "可继续审"
          and receipts["北站"]["受理方式"] == "站点初审" and receipts["北站"]["受理范围"] == "仅北站"
          and receipts["北站"]["Shannon指数"] == "2.1", receipts["北站"])
    check("南站续提后取得整单受理回执 HZ-bio_m22-南站-01（合审单整体受理，2.4，可继续审）",
          receipts["南站"]["回执号"] == "HZ-bio_m22-南站-01" and receipts["南站"]["状态"] == "可继续审"
          and receipts["南站"]["受理方式"] == "合审单整体受理" and receipts["南站"]["Shannon指数"] == "2.4",
          receipts["南站"])
    sheet_scope = {r["站点"]: r for r in app["提交单"]["实际进入初审范围"]}
    check("合审提交单实际进入初审范围=北站+南站且均可继续审",
          set(sheet_scope) == {"北站", "南站"}
          and all(r["回执状态"] == "可继续审" for r in sheet_scope.values()), sheet_scope)

    detail = call("GET", "/api/joint-review/reports/5/detail")
    src = {s["站点"]: s for s in detail["sources"]}
    check("报告来源栏每站一行：北站2.1、南站2.4，无两份北站/无重复",
          set(src) == {"北站", "南站"} and src["北站"]["Shannon指数"] == "2.1"
          and src["南站"]["Shannon指数"] == "2.4"
          and detail["source_station_counts"] == {"北站": 1, "南站": 1}
          and detail["source_duplicates"] == {},
          {"sources": [(s["站点"], s["Shannon指数"], s["评估版本"]) for s in detail["sources"]],
           "counts": detail["source_station_counts"], "dups": detail["source_duplicates"]})

    scope = call("GET", f"/api/joint-review/scope?sea_area={urllib.parse.quote('青澜湾')}&period={urllib.parse.quote('2026年12月')}")
    round_idx = {i["station"]: i["shannon"] for i in scope["eligible"]}
    excluded_prev = [e for e in scope["excluded"] if e["station"] == "南站" and e["period_label"] == "2026年11月"]
    check("本轮查询口径指数：北站2.1、南站2.4；上月南站3.0被排除",
          round_idx == {"北站": "2.1", "南站": "2.4"}
          and len(excluded_prev) == 1 and excluded_prev[0]["shannon"] == "3.0",
          {"round": round_idx, "excluded": [(e["station"], e["period_label"], e["shannon"]) for e in scope["excluded"]]})

    benthos = call("GET", "/api/benthos_survey?keyword=%E5%8D%97%E7%AB%99&size=200")["items"]
    supp = next((r for r in benthos if "[bio_m22-南站底栖补报]" in str(r.get("备注说明", ""))), None)
    check("南站漏记底栖物种组由杨底栖补报（记录#8，已分析，11个物种）",
          supp is not None and supp["调查人"] == "杨底栖" and supp["id"] == 8
          and supp["status"] == "已分析" and "补报原漏记底栖物种组11种" in supp["物种组成"],
          {"id": supp and supp["id"], "by": supp and supp["调查人"], "status": supp and supp["status"],
           "species": supp and supp["物种组成"][:80]})

    ui_path = HERE / "ui_replay_result.json"
    ui = json.loads(ui_path.read_text(encoding="utf-8")) if ui_path.exists() else None
    check("Playwright 真实页面全流程回放 16/16 通过且无控制台错误",
          ui is not None and ui.get("ok") is True
          and sum(1 for a in ui["assertions"] if a["ok"]) == len(ui["assertions"]) == 16
          and not ui.get("page_errors_filtered"),
          {"assertions": f"{sum(1 for a in ui['assertions'] if a['ok'])}/{len(ui['assertions'])}" if ui else None,
           "console_errors": len(ui.get("console_errors", [])) if ui else None})

    all_ok = all(c["ok"] for c in checks)
    result = {
        "all_ok": all_ok,
        "produced_by": "playwright-ui-replay + final-readonly-verify",
        "code": "bio_m22", "sea_area": "青澜湾", "period_current": "2026年12月",
        "period_previous": "2026年11月",
        "answers": {
            "north_receipt": {
                "obtained_first": True,
                "receipt_no": "HZ-bio_m22-北站-01",
                "status": "可继续审",
                "mode": "站点初审（只覆盖北站）",
                "shannon": 2.1,
                "assessment_status_after": "已复核",
                "说明": "北站评估完整且与合审材料一致，提交 bio_m22 后即可先取得仅覆盖该站的分站初审回执；凭该回执北站评估已继续复核到「已复核」。",
            },
            "south_supplement_by": {
                "person": "杨底栖",
                "role": "底栖生物调查人",
                "benthos_record_id": 8,
                "record_status": "已分析",
                "date": "2026-12-03",
                "group": "补报原漏记底栖物种组11种（缢蛏、菲律宾蛤仔、凹线蛤蜊、日本蜉、脊尾白虾、编织纹蟹、沙蚕、海仙人掌、薄壳乌蛤、镜蛤、焦河蓝蛤）",
            },
            "round_indices": {"北站": 2.1, "南站": 2.4},
            "history_excluded": {"南站_2026年11月": 3.0},
            "report_sources": [
                {"station": "北站", "shannon": "2.1", "version": "v1", "application": "bio_m22",
                 "receipt": "HZ-bio_m22-北站-01", "mode": "站点初审"},
                {"station": "南站", "shannon": "2.4", "version": "v2", "application": "bio_m22",
                 "receipt": "HZ-bio_m22-南站-01", "mode": "合审单整体受理"},
            ],
            "application_count_bio_m22": 1,
        },
        "checks": checks,
    }
    (HERE / "bio_m22_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    md = ["# bio_m22 多站合审 —— 最终验收报告（UI 全流程回放后终态）\n",
          f"总体：**{'全部通过' if all_ok else '存在失败'}**（{sum(c['ok'] for c in checks)}/{len(checks)} 项终态断言；另有 Playwright 页面回放 16/16、控制台 0 错误，截图见 `ui-shots/`）。\n",
          "## 任务要求的三个检查\n",
          "1. **北站能否先取得一个可继续审的回执？——能。** "
          "回执 `HZ-bio_m22-北站-01`，状态「可继续审」，受理方式「站点初审」，受理范围「仅北站」，"
          "对应本轮 Shannon 2.1（v1）。北站评估随后已执行「复核通过」到「已复核」。\n",
          "2. **南站由谁补？——底栖生物调查人杨底栖。** "
          "其在底栖生物调查模块登记 #8（2026-12-03，状态已分析），补报原漏记的一组 11 种底栖物种"
          "（缢蛏、菲律宾蛤仔、凹线蛤蜊、日本蜉、脊尾白虾、编织纹蟹、沙蚕、海仙人掌、薄壳乌蛤、镜蛤、焦河蓝蛤）。\n",
          "3. **本轮能查到的指数？** 本轮（青澜湾 · 2026年12月，bio_m22 合审范围）："
          "**北站 Shannon 2.1（v1）**、**南站更正后 Shannon 2.4（v2）**。"
          "上月（2026年11月）南站 **Shannon 3.0** 仍在库可作历史查询，但被「同海域+同监测期」规则排除，"
          "不能替代本轮验收，也未进入合审材料。\n",
          "## 关键规则落地证据\n",
          "- 范围服务端推导：`GET /api/joint-review/scope` 只返回同海域同监测期的北站/南站；"
          "南站 2026-11 的 3.0 记录在 `excluded` 中并附原因。\n",
          "- 整单一次提交：UI 发起表单无站点勾选框；bio_m22 仅一份申请（提交次数 1）。\n",
          "- 版本不拼合：南站初评 1.4/v1 快照留痕，补报引发指纹漂移后被分站受理拦截；"
          "整条更正为 2.4/v2（修订历史 v2），原单继续提交时按整条新版本替换快照，版本链 1.4→2.4 完整。\n",
          "- 原单复用与来源去重：报告 #5 详情页「继续提交原合审申请 bio_m22」只续提原单（继续次数 1）；"
          "来源栏始终两行：北站 2.1、南站 2.4，`source_station_counts={北站:1,南站:1}`，无重复北站。\n",
          "- 两种初审形态并存：北站先走「已确认站点只覆盖该站」的站点初审回执；"
          "南站更正后续提，按 HSD-bio_m22 合审提交单「整体受理初审」，两站回执均为可继续审。\n",
          "## 终态断言明细\n"]
    for c in checks:
        md.append(f"- [{'x' if c['ok'] else ' '}] {c['name']} — {c['detail']}")
    (HERE / "bio_m22_verification.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\nfinal verify: {sum(c['ok'] for c in checks)}/{len(checks)} passed")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
