#!/usr/bin/env python3
"""bio_m22 多站合审端到端场景驱动 + 验收检查。

按任务书顺序执行：
  1. 建同一海域（青澜湾）的北站/南站登记；
  2. 录本轮（2026年12月）北站 Shannon 2.1、南站初评 1.4，另留上月（2026年11月）南站 3.0；
  3. 建本期评价报告（编制人 孔报告）；
  4. 审核员 魏审核 提交 bio_m22 合审申请，北站+南站整单一并送出；
  5. 南站补报一组原漏记底栖物种（补报人 杨底栖）→ 合审材料与工作台版本出现差异；
  6. 北站先取得“可继续审”的分站初审回执，并据此继续复核；
  7. 南站当月评估整条更正 1.4 → 2.4（新版本 v2，留修订历史，不拼合）；
  8. 重新打开报告详情，从页面找到原 bio_m22 并“继续提交”（复用原单）；
  9. 校验来源栏无两份北站、本轮可查指数为 北站2.1 / 南站2.4，上月南站3.0 被排除。

只使用标准库；可重复运行（按唯一标记复用已建数据，终态校验幂等）。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = os.environ.get("BIO_M22_BASE", "http://127.0.0.1:8000")
STAGE = os.environ.get("BIO_M22_STAGE", "full")  # full | setup（setup 只造底账，交给 UI 回放）
SEA = "青澜湾"
PERIOD_CUR = "2026年12月"
PERIOD_PREV = "2026年11月"
PERIOD_KEY_CUR = "2026-12"
CODE = "bio_m22"
REVIEWER = "魏审核"
PREPARER = "孔报告"
BENTHOS_BY = "杨底栖"
NORTH_ASSESSOR = "陈生态"
SOUTH_ASSESSOR = "杨生态"

RESULT_PATH = Path(__file__).parent / "bio_m22_result.json"
MD_PATH = Path(__file__).parent / "bio_m22_verification.md"

checks: list[dict] = []
events: list[str] = []


def log(msg: str) -> None:
    events.append(msg)
    print(f"[scene] {msg}")


def check(name: str, ok: bool, detail="") -> bool:
    checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})
    print(f"[{'PASS' if ok else 'FAIL'}] {name} :: {detail}")
    return bool(ok)


def call(method: str, path: str, payload=None):
    data = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, {"detail": raw}


def list_all(module: str) -> list[dict]:
    _, body = call("GET", f"/api/{module}?size=200&page=1")
    return body.get("items", [])


def create(module: str, values: dict) -> dict:
    _, body = call("POST", f"/api/{module}", {"values": values})
    if not body.get("ok"):
        raise RuntimeError(f"创建 {module} 失败: {body.get('message')} :: {values}")
    return body["entry"]


def update(module: str, entry_id: int, values: dict) -> dict:
    _, body = call("PUT", f"/api/{module}/{entry_id}", {"values": values})
    if not body.get("ok"):
        raise RuntimeError(f"更正 {module}#{entry_id} 失败: {body.get('message')}")
    return body["entry"]


def action(module: str, entry_id: int, act: str) -> dict:
    _, body = call("POST", f"/api/{module}/{entry_id}/actions", {"action": act})
    if not body.get("ok"):
        raise RuntimeError(f"动作 {act} on {module}#{entry_id} 失败: {body.get('message')}")
    return body["entry"]


def find_by(rows: list[dict], **kw) -> dict | None:
    for row in rows:
        if all(str(row.get(k)) == str(v) for k, v in kw.items()):
            return row
    return None


def ensure_station(code_no: str, name: str, coords: str) -> dict:
    rows = list_all("station_register")
    existing = find_by(rows, 站点编号=code_no)
    if existing:
        log(f"站点已存在：{name} id={existing['id']} status={existing.get('status')}")
        station = existing
    else:
        station = create("station_register", {
            "站点编号": code_no, "站点名称": name, "所属海域": SEA,
            "经纬坐标": coords, "站点类型": "综合监测站", "建站日期": "2024-05-01",
            "登记人": "张海洋", "备注说明": f"bio_m22 多站合审范围站点（{name}）",
        })
        log(f"登记站点：{name} id={station['id']}")
    if station.get("status") in ("待建站",):
        action("station_register", station["id"], "确认建站")
    if station.get("status") != "运行中":
        action("station_register", station["id"], "启用站点")
    return find_by(list_all("station_register"), 站点编号=code_no) or station


def ensure_survey(module: str, marker: str, values: dict, advance: list[str] | None = None) -> dict:
    rows = list_all(module)
    existing = next((r for r in rows if marker in str(r.get("备注说明", ""))), None)
    if existing:
        log(f"{module} 记录已存在 id={existing['id']}（{marker}）")
        return existing
    entry = create(module, values)
    log(f"新建 {module} id={entry['id']}（{marker}）")
    for act in advance or []:
        try:
            action(module, entry["id"], act)
        except RuntimeError as exc:
            log(f"  动作 {act} 跳过：{exc}")
    return entry


def main() -> int:
    # ── 0. 健康检查 ───────────────────────────────────────────
    status, health = call("GET", "/api/health")
    check("后端健康检查", status == 200 and health.get("ok") is True, health)

    # ── 1. 同一海域的北站、南站 ──────────────────────────────
    north_station = ensure_station("STAT-BIO-M22-N", "北站", "122.5E, 30.8N")
    south_station = ensure_station("STAT-BIO-M22-S", "南站", "122.6E, 30.2N")
    check("北站/南站登记在同一海域",
          north_station["所属海域"] == SEA and south_station["所属海域"] == SEA
          and north_station["status"] == "运行中" and south_station["status"] == "运行中",
          f"{north_station['站点名称']}→{north_station['所属海域']}；{south_station['站点名称']}→{south_station['所属海域']}")

    # ── 2. 本轮调查底账（浮游/沉积/底栖初查）──────────────────
    ensure_survey("plankton_survey", "[bio_m22-北站浮游]", {
        "调查站点": "北站", "网具型号": "WP2-200μm", "采样深度": "0-30m",
        "优势物种": "中华哲水蚤", "个体密度": "168ind/m³", "调查人": "陈浮游",
        "调查日期": "2026-12-01", "备注说明": "[bio_m22-北站浮游] 本轮浮游动物拖网",
    }, advance=["开始调查", "提交记录", "鉴定物种"])
    ensure_survey("plankton_survey", "[bio_m22-南站浮游]", {
        "调查站点": "南站", "网具型号": "WP2-200μm", "采样深度": "0-25m",
        "优势物种": "拟哲水蚤", "个体密度": "205ind/m³", "调查人": "陈浮游",
        "调查日期": "2026-12-01", "备注说明": "[bio_m22-南站浮游] 本轮浮游动物拖网",
    }, advance=["开始调查", "提交记录", "鉴定物种"])
    north_benthos = ensure_survey("benthos_survey", "[bio_m22-北站底栖]", {
        "调查站点": "北站", "底质类型": "泥质粉砂", "采样工具": "箱式采样器0.1m²",
        "物种组成": "多毛类、双壳类、甲壳类共18种", "生物量": "48.6g/m²",
        "调查人": BENTHOS_BY, "调查日期": "2026-12-02",
        "备注说明": "[bio_m22-北站底栖] 本轮北站底栖完整调查",
    }, advance=["开始调查", "提交报告", "鉴定分析"])
    south_benthos_v1 = ensure_survey("benthos_survey", "[bio_m22-南站底栖初查]", {
        "调查站点": "南站", "底质类型": "砂质泥", "采样工具": "抓斗式采泥器",
        "物种组成": "初查记录底栖物种9种（另有一组漏记，待补报）", "生物量": "31.2g/m²",
        "调查人": BENTHOS_BY, "调查日期": "2026-12-02",
        "备注说明": "[bio_m22-南站底栖初查] 南站本轮底栖初查",
    }, advance=["开始调查", "提交报告", "鉴定分析"])
    ensure_survey("sediment_analysis", "[bio_m22-北站沉积]", {
        "采样站点": "北站", "采样深度": "0-10cm", "粒度组成": "粉砂62%粘土27%砂11%",
        "有机碳含量": "0.91%", "重金属指标": "Cu 22mg/kg, Pb 16mg/kg, Zn 48mg/kg",
        "分析人": "周沉积", "分析日期": "2026-12-02", "备注说明": "[bio_m22-北站沉积] 本轮沉积分析",
    }, advance=["开始分析", "提交结果", "复核通过"])
    ensure_survey("sediment_analysis", "[bio_m22-南站沉积]", {
        "采样站点": "南站", "采样深度": "0-8cm", "粒度组成": "砂48%粉砂38%粘土14%",
        "有机碳含量": "0.58%", "重金属指标": "Cu 17mg/kg, Zn 41mg/kg",
        "分析人": "吴地质", "分析日期": "2026-12-02", "备注说明": "[bio_m22-南站沉积] 本轮沉积分析",
    }, advance=["开始分析", "提交结果", "复核通过"])

    # ── 3. 三条多样性指数：北2.1 / 南当月1.4 / 南上月3.0 ──────
    bio_rows = list_all("biodiversity_index")
    north_bio = next((r for r in bio_rows if r.get("评估区域") == "北站"
                      and r.get("监测周期") == PERIOD_CUR), None)
    if north_bio is None:
        north_bio = create("biodiversity_index", {
            "评估区域": "北站", "监测周期": PERIOD_CUR,
            "Shannon指数": "2.1", "Simpson指数": "0.71",
            "物种丰富度": "36种", "均匀度指数": "0.68",
            "评估人": NORTH_ASSESSOR, "评估日期": "2026-12-02",
            "备注说明": "[bio_m22-北站本轮] bio_m22 合审范围·北站完整实际评估",
        })
        log(f"录入北站本轮 Shannon 2.1 id={north_bio['id']}")
    if north_bio.get("status") == "待评估":
        action("biodiversity_index", north_bio["id"], "提交评估")
    north_bio = find_by(list_all("biodiversity_index"), id=north_bio["id"]) or north_bio
    check("北站本轮 Shannon=2.1", str(north_bio.get("Shannon指数")) == "2.1",
          f"id={north_bio['id']} 周期={north_bio.get('监测周期')} 版本={north_bio.get('评估版本','v1')}")

    south_cur = next((r for r in list_all("biodiversity_index") if r.get("评估区域") == "南站"
                      and r.get("监测周期") == PERIOD_CUR), None)
    if south_cur is None:
        south_cur = create("biodiversity_index", {
            "评估区域": "南站", "监测周期": PERIOD_CUR,
            "Shannon指数": "1.4", "Simpson指数": "0.42",
            "物种丰富度": "21种", "均匀度指数": "0.40",
            "评估人": SOUTH_ASSESSOR, "评估日期": "2026-12-02",
            "备注说明": "[bio_m22-南站本轮初评] bio_m22 合审范围·南站初评（底栖物种尚未补全）",
        })
        log(f"录入南站当月初评 Shannon 1.4 id={south_cur['id']}")
    if south_cur.get("status") == "待评估":
        action("biodiversity_index", south_cur["id"], "提交评估")
    south_cur = find_by(list_all("biodiversity_index"), id=south_cur["id"]) or south_cur
    check("南站当月初评 Shannon=1.4（更正前）", str(south_cur.get("Shannon指数")) == "1.4",
          f"id={south_cur['id']} 版本={south_cur.get('评估版本','v1')}")

    south_prev = next((r for r in list_all("biodiversity_index") if r.get("评估区域") == "南站"
                       and r.get("监测周期") == PERIOD_PREV), None)
    if south_prev is None:
        south_prev = create("biodiversity_index", {
            "评估区域": "南站", "监测周期": PERIOD_PREV,
            "Shannon指数": "3.0", "Simpson指数": "0.85",
            "物种丰富度": "52种", "均匀度指数": "0.74",
            "评估人": SOUTH_ASSESSOR, "评估日期": "2026-11-28",
            "备注说明": "[bio_m22-南站上月] 上月南站评估，仅作历史趋势，不进入 bio_m22 本轮合审",
        })
        log(f"保留上月南站 Shannon 3.0 id={south_prev['id']}")
    if south_prev.get("status") != "已复核":
        action("biodiversity_index", south_prev["id"], "复核通过")
    south_prev = find_by(list_all("biodiversity_index"), id=south_prev["id"]) or south_prev
    check("上月南站 Shannon=3.0 留存且已复核",
          str(south_prev.get("Shannon指数")) == "3.0" and south_prev.get("status") == "已复核",
          f"id={south_prev['id']} 周期={south_prev.get('监测周期')} status={south_prev.get('status')}")

    # ── 4. 本期评价报告（编制人 孔报告）──────────────────────
    report = next((r for r in list_all("assessment_report")
                   if r.get("报告标题") == "2026年12月青澜湾北站南站多站合审评价报告"), None)
    if report is None:
        report = create("assessment_report", {
            "报告标题": "2026年12月青澜湾北站南站多站合审评价报告",
            "监测周期": PERIOD_CUR, "评价海域": SEA, "环境等级": "一般",
            "主要结论": "北站多样性中等偏上（Shannon 2.1）；南站经漏记底栖物种补报与整条更正后 Shannon 2.4",
            "编制人": PREPARER, "报告状态": "编写中",
            "备注说明": "bio_m22 多站合审报告；来源以合审提交单 HSD-bio_m22 为准",
        })
        log(f"建立本期评价报告 id={report['id']}（编制人 {PREPARER}）")
    report_id = report["id"]
    check("本期报告存在且编制人为孔报告", report.get("编制人") == PREPARER,
          f"report_id={report_id} title={report.get('报告标题')}")

    if STAGE == "setup":
        manifest = {
            "report_id": report_id,
            "north_station_id": north_station["id"],
            "south_station_id": south_station["id"],
            "north_bio_id": north_bio["id"],
            "south_current_bio_id": south_cur["id"],
            "south_prev_bio_id": south_prev["id"],
            "sea_area": SEA, "period_current": PERIOD_CUR, "period_previous": PERIOD_PREV,
            "code": CODE,
        }
        Path(__file__).parent.joinpath("ui_replay_setup.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[setup] base data ready: {manifest}")
        return 0

    # ── 5. 范围预览：只认同海域同监测期 ──────────────────────
    _, scope = call("GET", f"/api/joint-review/scope?sea_area={urllib.parse.quote(SEA)}&period={urllib.parse.quote(PERIOD_CUR)}")
    eligible = {i["station"]: i for i in scope.get("eligible", [])}
    excluded = scope.get("excluded", [])
    check("合审范围恰好为北站+南站（2026年12月）",
          set(eligible) == {"北站", "南站"}
          and eligible["北站"]["shannon"] == "2.1" and eligible["南站"]["shannon"] == "1.4",
          f"eligible={ {k: v['shannon'] for k,v in eligible.items()} }")
    prev_excluded = [e for e in excluded if e["station"] == "南站" and e["period_label"] == PERIOD_PREV]
    check("上月南站 3.0 被监测期规则排除",
          len(prev_excluded) == 1 and prev_excluded[0]["shannon"] == "3.0",
          f"excluded={[(e['station'], e['period_label'], e['shannon']) for e in excluded]}")

    # ── 6. 审核员提交 bio_m22 原合审申请（整单一次）────────────
    _, app_body = call("POST", "/api/joint-review/applications", {
        "code": CODE, "sea_area": SEA, "period": PERIOD_CUR,
        "reviewer": REVIEWER, "preparer": PREPARER, "report_id": report_id,
        "remark": "审核员将北站、南站评估一并送出；无站点勾选",
    })
    if not app_body.get("ok") and "已存在" not in app_body.get("message", ""):
        raise RuntimeError(f"bio_m22 提交失败: {app_body}")
    app = app_body["application"]
    log(f"原合审申请 {CODE} 状态={app['状态']} 提交次数={app.get('提交次数')}")
    check("bio_m22 原申请已发出且单内含北站、南站",
          app["申请单号"] == CODE and {i["station"] for i in app["范围"]} == {"北站", "南站"}
          and len(app["来源"]) == 2,
          f"status={app['状态']} sheet={app['提交单']['提交单号']} sources={[s['站点'] for s in app['来源']]}")

    # ── 7. 南站补报漏记底栖物种组（杨底栖补）──────────────────
    supp = ensure_survey("benthos_survey", "[bio_m22-南站底栖补报]", {
        "调查站点": "南站", "底质类型": "泥质粉砂", "采样工具": "箱式采样器0.1m²+补采拖网",
        "物种组成": "补报原漏记底栖物种组11种：缢蛏、菲律宾蛤仔、凹线蛤蜊、日本蜉、"
                    "脊尾白虾、编织纹蟹、沙蚕、海仙人掌、薄壳乌蛤、镜蛤、焦河蓝蛤",
        "生物量": "63.8g/m²", "调查人": BENTHOS_BY, "调查日期": "2026-12-03",
        "备注说明": "[bio_m22-南站底栖补报] bio_m22 合审期间补报：南站原来漏记的一组底栖物种，由杨底栖补报并鉴定",
    }, advance=["开始调查", "提交报告", "鉴定分析"])
    south_supplementer = supp.get("调查人")
    check("南站漏记底栖物种组已补报，补报人为杨底栖",
          south_supplementer == BENTHOS_BY and "补报" in supp.get("物种组成", "")
          and "[bio_m22-南站底栖补报]" in supp.get("备注说明", ""),
          f"benthos_id={supp['id']} 调查人={south_supplementer} 状态={supp.get('status')}")

    # 补报后南站材料与工作台出现版本差异
    _, detail_body = call("GET", f"/api/joint-review/applications/{CODE}")
    detail = detail_body["application"]
    south_item = next(i for i in detail["范围"] if i["station"] == "南站")
    north_item = next(i for i in detail["范围"] if i["station"] == "北站")
    check("补报后南站合审材料与工作台版本不一致（指纹漂移）",
          south_item["drift"] is True and any(c["field"] == "底栖物种材料指纹" for c in south_item["drift_changes"]),
          f"drift_changes={[c['field'] for c in south_item['drift_changes']]}")
    check("北站材料仍与工作台一致（可先行受理）", north_item["drift"] is False,
          f"north drift_changes={north_item['drift_changes']}")

    # ── 8. 北站先取“可继续审”回执，并继续复核 ────────────────
    _, acc_n = call("POST", f"/api/joint-review/applications/{CODE}/accept",
                    {"mode": "station", "station": "北站", "actor": REVIEWER,
                     "note": "北站评估完整且版本一致，先出分站初审回执"})
    check("北站取得可继续审回执（仅覆盖该站的初审）",
          acc_n.get("ok") and acc_n["application"]["回执"][-1]["状态"] == "可继续审"
          and acc_n["application"]["回执"][-1]["受理方式"] == "站点初审"
          and acc_n["application"]["回执"][-1]["站点"] == "北站",
          acc_n.get("message", ""))
    north_receipt = next(r for r in acc_n["application"]["回执"] if r["站点"] == "北站")
    # 凭回执继续北站自身的逐条复核
    north_after = action("biodiversity_index", north_bio["id"], "复核通过")
    check("北站凭回执继续完成复核（评估状态→已复核，Shannon 仍为 2.1）",
          north_after.get("status") == "已复核" and str(north_after.get("Shannon指数")) == "2.1",
          f"north_bio_id={north_bio['id']} status={north_after.get('status')} shannon={north_after.get('Shannon指数')}")

    # 南站在版本不一致时申请分站受理应被拦截（防拼合/防旧材料）
    _, acc_s_blocked = call("POST", f"/api/joint-review/applications/{CODE}/accept",
                            {"mode": "station", "station": "南站", "actor": REVIEWER})
    check("南站未更正前分站受理被版本一致性规则拦截",
          acc_s_blocked.get("ok") is False and "版本不一致" in acc_s_blocked.get("message", ""),
          acc_s_blocked.get("message", "")[:80])

    # ── 9. 一边合审一边把当月南站更正到 2.4（整条新版本）──────
    south_updated = update("biodiversity_index", south_cur["id"], {
        "评估区域": "南站", "监测周期": PERIOD_CUR,
        "Shannon指数": "2.4", "Simpson指数": "0.63",
        "物种丰富度": "43种", "均匀度指数": "0.61",
        "评估人": SOUTH_ASSESSOR, "评估日期": "2026-12-03",
        "备注说明": "[bio_m22-南站本轮更正v2] 漏记底栖物种组补报后，按完整调查结果整条重新评估；"
                    "不与初评物种/指数拼合",
        "_correction_note": "南站底栖补报后当月指数更正 1.4→2.4（bio_m22 合审期间）",
    })
    action("biodiversity_index", south_cur["id"], "提交评估")
    hist = south_updated.get("修订历史", [])
    check("南站当月评估整条更正为 Shannon 2.4 并生成 v2 修订留痕",
          str(south_updated.get("Shannon指数")) == "2.4"
          and south_updated.get("评估版本") == "v2"
          and hist and hist[-1].get("版本") == "v2",
          f"id={south_cur['id']} shannon={south_updated.get('Shannon指数')} version={south_updated.get('评估版本')} history={[h.get('版本') for h in hist]}")

    # ── 10. 重新打开报告详情页，找到原 bio_m22 继续提交 ────────
    _, rd_before = call("GET", f"/api/joint-review/reports/{report_id}/detail")
    check("报告详情页能找到已发出的原合审申请 bio_m22（仅此一单）",
          len(rd_before.get("applications", [])) == 1
          and rd_before["applications"][0]["申请单号"] == CODE,
          f"applications={[a['申请单号'] for a in rd_before.get('applications', [])]}")
    check("继续前来源栏按站点去重（北站、南站各一行）",
          rd_before.get("source_station_counts") == {"北站": 1, "南站": 1},
          rd_before.get("source_station_counts"))

    _, cont = call("POST", f"/api/joint-review/applications/{CODE}/continue",
                   {"actor": PREPARER,
                    "note": "南站更正已提交；重新打开报告详情页，凭合审提交单继续提交原申请 bio_m22"})
    check("原单继续提交成功（复用 bio_m22，不新建申请）",
          cont.get("ok") is True and cont["application"]["申请单号"] == CODE
          and cont["application"].get("继续次数") == 1,
          cont.get("message", ""))
    cont_app = cont["application"]
    south_final = next(i for i in cont_app["范围"] if i["station"] == "南站")
    north_final = next(i for i in cont_app["范围"] if i["station"] == "北站")
    check("续提后南站材料替换为完整 v2（Shannon 2.4）且与工作台一致，无拼合",
          south_final["shannon"] == "2.4" and south_final["assessment_version"] == "v2"
          and south_final["drift"] is False
          and [v["shannon"] for v in cont_app["材料版本链"]["南站"]] == ["1.4", "2.4"],
          f"south snapshot={south_final['shannon']}/{south_final['assessment_version']} drift={south_final['drift']} chain={[(v['material_version'],v['shannon']) for v in cont_app['材料版本链']['南站']]}")
    check("北站材料保持 2.1/v1 且一致",
          north_final["shannon"] == "2.1" and north_final["assessment_version"] == "v1" and north_final["drift"] is False,
          f"north={north_final['shannon']}/{north_final['assessment_version']}")
    accept_info = cont_app["提交单"].get("初审受理") or {}
    sheet_scope = cont_app["提交单"].get("实际进入初审范围", [])
    check("合审提交单按整单整体受理初审，实际范围含北站+南站",
          accept_info.get("方式") == "合审单整体受理"
          and {r["站点"] for r in sheet_scope} == {"北站", "南站"}
          and all(r["回执状态"] == "可继续审" for r in sheet_scope),
          f"accept={accept_info.get('方式')} scope={[(r['站点'],r['Shannon指数'],r['受理方式'],r['回执号']) for r in sheet_scope]}")
    south_receipt = next((r for r in cont_app["回执"] if r["站点"] == "南站"), None)
    north_receipt_final = next((r for r in cont_app["回执"] if r["站点"] == "北站"), None)
    check("南站取得整单受理回执（2.4，可继续审）；北站原分站回执保留",
          south_receipt and south_receipt["状态"] == "可继续审" and south_receipt["Shannon指数"] == "2.4"
          and south_receipt["受理方式"] == "合审单整体受理"
          and north_receipt_final["回执号"] == north_receipt["回执号"]
          and north_receipt_final["受理方式"] == "站点初审",
          f"north={north_receipt_final['回执号']}/{north_receipt_final['受理方式']}; south={south_receipt and south_receipt['回执号']}/{south_receipt['受理方式']}")

    # ── 11. 终态：报告来源栏不得有两份北站 ────────────────────
    _, rd_after = call("GET", f"/api/joint-review/reports/{report_id}/detail")
    src = {s["站点"]: s for s in rd_after["sources"]}
    check("报告来源栏恰好两行：北站2.1、南站2.4（无两份北站）",
          set(src) == {"北站", "南站"}
          and src["北站"]["Shannon指数"] == "2.1" and src["南站"]["Shannon指数"] == "2.4"
          and rd_after.get("source_station_counts") == {"北站": 1, "南站": 1}
          and rd_after.get("source_duplicates") == {},
          f"sources={[(s['站点'],s['Shannon指数'],s['评估版本'],s['申请单号']) for s in rd_after['sources']]} counts={rd_after.get('source_station_counts')}")
    _, apps_body = call("GET", "/api/joint-review/applications")
    code_apps = [a for a in apps_body.get("items", []) if a.get("申请单号") == CODE]
    check("系统中 bio_m22 原合审申请只有一份（重提未新建）", len(code_apps) == 1,
          f"bio_m22 count={len(code_apps)}; all codes={[a['申请单号'] for a in apps_body.get('items',[])]}")
    _, report_raw = call("GET", f"/api/assessment_report/{report_id}")
    check("报告档案回写合审单号 HSD-bio_m22",
          report_raw.get("合审申请单号") == CODE and report_raw.get("合审提交单号") == f"HSD-{CODE}",
          {k: report_raw.get(k) for k in ("id", "合审申请单号", "合审提交单号")})

    # ── 12. 本轮能查到的指数（最终查询口径）──────────────────
    _, scope_final = call("GET", f"/api/joint-review/scope?sea_area={urllib.parse.quote(SEA)}&period={urllib.parse.quote(PERIOD_CUR)}")
    round_idx = {i["station"]: {"shannon": i["shannon"], "version": i["assessment_version"],
                                 "assessment_id": i["assessment_id"], "assessor": i["assessor"]}
                 for i in scope_final["eligible"]}
    all_bio = list_all("biodiversity_index")
    south_all = [r for r in all_bio if r.get("评估区域") == "南站"]
    south_history = [{"id": r["id"], "period": r.get("监测周期"), "shannon": r.get("Shannon指数"),
                      "status": r.get("status"), "version": r.get("评估版本", "v1")} for r in south_all]
    north_all = [r for r in all_bio if r.get("评估区域") == "北站"]
    _, benthos_south = call("GET", f"/api/benthos_survey?keyword={urllib.parse.quote('南站')}&size=200")
    south_benthos_rows = benthos_south.get("items", [])
    supplement_rows = [r for r in south_benthos_rows if "补报" in str(r.get("备注说明", ""))]
    check("本轮口径可查指数：北站 2.1、南站更正后 2.4",
          round_idx.get("北站", {}).get("shannon") == "2.1"
          and round_idx.get("南站", {}).get("shannon") == "2.4",
          json.dumps(round_idx, ensure_ascii=False))
    check("上月南站 3.0 仍可作为历史记录查到，但不属于本轮",
          any(h["period"] == PERIOD_PREV and h["shannon"] == "3.0" for h in south_history)
          and all(not (h["period"] == PERIOD_CUR and h["shannon"] == "3.0") for h in south_history),
          json.dumps(south_history, ensure_ascii=False))
    check("南站补报人可在底栖模块查到：杨底栖",
          len(supplement_rows) == 1 and supplement_rows[0].get("调查人") == BENTHOS_BY,
          f"south benthos rows={[(r['id'], r.get('调查人'), r.get('调查日期')) for r in south_benthos_rows]}")

    # ── 结果落盘 ─────────────────────────────────────────────
    all_ok = all(c["ok"] for c in checks)
    result = {
        "all_ok": all_ok,
        "code": CODE,
        "sea_area": SEA,
        "period_current": PERIOD_CUR,
        "period_previous": PERIOD_PREV,
        "answers": {
            "north_receipt": {
                "obtained": True,
                "receipt_no": north_receipt["回执号"],
                "status": north_receipt["状态"],
                "mode": north_receipt["受理方式"],
                "scope": north_receipt["受理范围"],
                "shannon": north_receipt["Shannon指数"],
                "note": "北站材料完整且与工作台一致，提交后即可先取得仅覆盖北站的分站初审回执，状态可继续审；随后北站评估已复核通过。",
            },
            "south_supplement_by": {
                "person": south_supplementer,
                "benthos_record_id": supp["id"],
                "group": supp["物种组成"],
                "date": supp["调查日期"],
            },
            "round_indices": round_idx,
            "south_history": south_history,
            "north_records": [{"id": r["id"], "period": r.get("监测周期"), "shannon": r.get("Shannon指数"),
                               "status": r.get("status"), "version": r.get("评估版本", "v1")} for r in north_all],
            "report_sources": [{"station": s["站点"], "shannon": s["Shannon指数"], "version": s["评估版本"],
                                 "application": s["申请单号"], "receipt": s["回执号"], "mode": s["受理方式"]}
                                for s in rd_after["sources"]],
            "application_count_code": len(code_apps),
        },
        "checks": checks,
        "events": events,
    }
    RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    md = []
    md.append("# bio_m22 多站合审场景验收结果\n")
    md.append(f"- 总体结论：**{'全部通过' if all_ok else '存在失败项'}**（{sum(c['ok'] for c in checks)}/{len(checks)}）\n")
    md.append("## 三个检查问题的答案\n")
    md.append(f"1. **北站能否先取得可继续审的回执？** 能。回执号 `{north_receipt['回执号']}`，"
              f"状态 `{north_receipt['状态']}`，受理方式「{north_receipt['受理方式']}」（仅覆盖北站，Shannon {north_receipt['Shannon指数']}）；"
              f"北站评估随后已走「复核通过」到已复核。\n")
    md.append(f"2. **南站由谁补？** 由底栖生物调查人 **{south_supplementer}** 补报一组原漏记底栖物种"
              f"（记录 id={supp['id']}，{supp['调查日期']}，11 个物种组）。\n")
    md.append(f"3. **本轮能查到的指数？** 本轮（{PERIOD_CUR}，{SEA}）：北站 Shannon **2.1**（v1）、"
              f"南站更正后 Shannon **2.4**（v2）。上月（{PERIOD_PREV}）南站 Shannon **3.0** 仍在库可查为历史，"
              f"但被监测期规则排除，不进入 bio_m22 本轮合审。\n")
    md.append("\n## 校验明细\n")
    for c in checks:
        md.append(f"- [{'x' if c['ok'] else ' '}] {c['name']} — {c['detail']}")
    MD_PATH.write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"\n=== {sum(c['ok'] for c in checks)}/{len(checks)} checks passed; result -> {RESULT_PATH}")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
