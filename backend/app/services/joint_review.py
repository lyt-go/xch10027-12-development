"""多站合审领域服务：同一海域、同一监测期的多个站点评估一次性合审。

业务规则（bio_m22 场景）：

1. 合审范围由“所选海域 + 同一监测期”在服务端推导，前端只展示、不提供站点勾选，
   编制人的原请求只点一次提交，范围以合审提交单为准。
2. 只有同一海域、同一监测期的站点评估能进入本轮合审；前一月的同站记录会被排除，
   不能替代本轮验收。
3. 交给报告的站点结论必须是一份完整的实际评估：指数、物种组成、版本同属一条记录。
   提交时对评估做整份快照（合审材料版本）；工作台更正产生新版本后，可在原申请上
   继续提交，系统按整条记录替换材料版本，绝不把复核前后的物种与指数拼合。
4. 原合审申请只有一个单号（如 bio_m22）；继续提交复用原单，不新建申请。
5. 报告“来源栏”按 (申请单号, 站点) 去重 upsert，重提原请求后每个站点只出现一次，
   不会出现两份北站。
6. 已确认且材料一致的站点可先取得“可继续审”的分站初审回执（只覆盖该站）；
   更正完成后在原单上继续提交，可按合审提交单整体受理初审。
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime
from typing import Any

from app.store import store

MODULE = "joint_review"

# 合审申请状态（自由流转，集中在此维护文案）
STATUS_SENT = "已发出"
STATUS_STATION_ACCEPTED = "分站初审受理"
STATUS_CONTINUED = "原单已继续提交"
STATUS_SHEET_ACCEPTED = "合审初审中"

RECEIPT_READY = "可继续审"


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def normalize_period(value: Any) -> tuple[str, str] | None:
    """把 2026-12 / 2026年12月 / 2026-12-03 / 2026年12月3日 统一成 (2026-12, 2026年12月)。"""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    match = re.search(r"(20\d{2})\s*[-年./]\s*(\d{1,2})(?:\s*[-月./]\s*\d{1,2}\s*日?)?", text)
    if not match:
        match = re.search(r"(20\d{2})\s*年\s*(\d{1,2})\s*月", text)
    if not match:
        return None
    year, month = int(match.group(1)), int(match.group(2))
    if not 1 <= month <= 12:
        return None
    return f"{year:04d}-{month:02d}", f"{year}年{month}月"


def period_of_assessment(row: dict[str, Any]) -> tuple[str, str] | None:
    """评估记录的监测期：优先显式“监测周期”，否则用评估日期的年月。"""
    for field in ("监测周期", "评估日期"):
        normalized = normalize_period(row.get(field))
        if normalized:
            return normalized
    return None


def _station_matches(station_name: str, area_text: str) -> bool:
    area_text = str(area_text or "")
    return bool(station_name) and (station_name == area_text.strip() or station_name in area_text)


def _fingerprint(payload: Any) -> str:
    raw = repr(payload).encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


class JointReviewService:
    """多站合审申请、合审提交单、回执与报告来源的全部领域逻辑。"""

    # ── 基础读取 ────────────────────────────────────────────

    def _apps(self) -> list[dict[str, Any]]:
        rows = store.rows(MODULE)
        return rows if isinstance(rows, list) else []

    def list_applications(self, *, report_id: int | None = None, sea_area: str | None = None) -> list[dict[str, Any]]:
        apps = self._apps()
        if report_id is not None:
            apps = [a for a in apps if a.get("report_id") == report_id]
        if sea_area:
            apps = [a for a in apps if a.get("海域") == sea_area.strip()]
        return sorted(apps, key=lambda a: int(a.get("id", 0)))

    def get_application(self, code: str) -> dict[str, Any] | None:
        return next((a for a in self._apps() if a.get("申请单号") == code), None)

    def options(self) -> dict[str, Any]:
        """供发起表单选择：海域 → 该海域站点 → 这些站点评估出现过的监测期。"""
        stations = store.rows("station_register")
        bio_rows = store.rows("biodiversity_index")
        areas: dict[str, dict[str, Any]] = {}
        for station in stations:
            area = str(station.get("所属海域", "")).strip()
            if not area:
                continue
            bucket = areas.setdefault(area, {"sea_area": area, "stations": [], "periods": set()})
            name = station.get("站点名称", "")
            if name and name not in bucket["stations"]:
                bucket["stations"].append(name)
        for bio in bio_rows:
            period = period_of_assessment(bio)
            region = str(bio.get("评估区域", ""))
            if not period:
                continue
            for bucket in areas.values():
                if any(_station_matches(name, region) for name in bucket["stations"]):
                    bucket["periods"].add(period[1])
        sea_areas = []
        for bucket in areas.values():
            sea_areas.append({
                "sea_area": bucket["sea_area"],
                "stations": bucket["stations"],
                "periods": sorted(bucket["periods"], reverse=True),
            })
        sea_areas.sort(key=lambda x: x["sea_area"])
        all_periods = sorted(
            {p[1] for bio in bio_rows for p in [period_of_assessment(bio)] if p},
            reverse=True,
        )
        return {"sea_areas": sea_areas, "periods": all_periods}

    # ── 范围推导（海域 + 监测期，服务端唯一事实来源）──────────

    def _benthos_groups(self, station: str) -> list[dict[str, Any]]:
        groups = []
        for row in store.rows("benthos_survey"):
            if _station_matches(station, row.get("调查站点", "")):
                groups.append({
                    "id": row.get("id"),
                    "物种组成": row.get("物种组成", ""),
                    "生物量": row.get("生物量", ""),
                    "调查人": row.get("调查人", ""),
                    "调查日期": row.get("调查日期", ""),
                    "状态": row.get("status", ""),
                    "备注说明": row.get("备注说明", ""),
                })
        return groups

    def _station_current_view(self, station: str, sea_area: str, period_key: str,
                              period_label: str) -> dict[str, Any] | None:
        """取某站点在指定监测期的那条“完整实际评估”（同一周期若有多条取最新 id）。"""
        candidates = []
        for row in store.rows("biodiversity_index"):
            if not _station_matches(station, row.get("评估区域", "")):
                continue
            period = period_of_assessment(row)
            if not period or period[0] != period_key:
                continue
            candidates.append(row)
        if not candidates:
            return None
        row = max(candidates, key=lambda r: int(r.get("id", 0)))
        return self._assessment_view(row, station, sea_area, period_label)

    def _assessment_view(self, row: dict[str, Any], station: str, sea_area: str,
                         period_label: str | None = None) -> dict[str, Any]:
        period = period_of_assessment(row)
        p_key, p_label = period or ("", period_label or "")
        missing = []
        shannon_raw = str(row.get("Shannon指数", "") or "").strip()
        try:
            shannon_value = float(shannon_raw)
            if shannon_value <= 0:
                missing.append("Shannon指数")
        except ValueError:
            shannon_value = None
            missing.append("Shannon指数")
        for field in ("Simpson指数", "物种丰富度", "评估人", "评估日期"):
            if not str(row.get(field, "") or "").strip():
                missing.append(field)
        groups = self._benthos_groups(station)
        fingerprint = _fingerprint([(g["id"], g["物种组成"], g["调查人"], g["调查日期"]) for g in groups])
        return {
            "assessment_id": row.get("id"),
            "station": station,
            "sea_area": sea_area,
            "period_key": p_key,
            "period_label": p_label,
            "assessment_version": str(row.get("评估版本", "v1")),
            "shannon": shannon_raw,
            "shannon_value": shannon_value,
            "simpson": str(row.get("Simpson指数", "") or ""),
            "richness": str(row.get("物种丰富度", "") or ""),
            "evenness": str(row.get("均匀度指数", "") or ""),
            "assessor": str(row.get("评估人", "") or ""),
            "assess_date": str(row.get("评估日期", "") or ""),
            "remark": str(row.get("备注说明", "") or ""),
            "status": str(row.get("status", "") or ""),
            "complete": not missing,
            "missing_fields": missing,
            "benthos_groups": groups,
            "species_fingerprint": fingerprint,
            "revision_history": row.get("修订历史", []),
        }

    def scope_preview(self, sea_area: str, period: str) -> dict[str, Any]:
        """推导合审范围：合格站点评估 + 因监测期不符被排除的同站记录。"""
        normalized = normalize_period(period)
        if normalized is None:
            return {"ok": False, "message": f"监测期无法识别：{period}（示例：2026年12月 或 2026-12）"}
        period_key, period_label = normalized
        sea_area = sea_area.strip()
        stations = [
            s.get("站点名称", "")
            for s in store.rows("station_register")
            if str(s.get("所属海域", "")).strip() == sea_area and s.get("站点名称")
        ]
        # 站点登记表里没有、但评估区域明确挂在该海域的站点也兜底纳入（通过海域内站点集合无法得知，
        # 因此再用报告/登记一致性：仅以登记表为准，避免把别的海区记录误纳）。
        eligible: list[dict[str, Any]] = []
        seen_assessment_ids: set[int] = set()
        for station in stations:
            view = self._station_current_view(station, sea_area, period_key, period_label)
            if view is not None:
                eligible.append(view)
                seen_assessment_ids.add(int(view["assessment_id"]))
        excluded: list[dict[str, Any]] = []
        for station in stations:
            for row in store.rows("biodiversity_index"):
                if not _station_matches(station, row.get("评估区域", "")):
                    continue
                period = period_of_assessment(row)
                if period and period[0] == period_key:
                    continue
                excluded.append({
                    "station": station,
                    "assessment_id": row.get("id"),
                    "period_label": period[1] if period else "未知监测期",
                    "shannon": str(row.get("Shannon指数", "") or ""),
                    "assessment_version": str(row.get("评估版本", "v1")),
                    "reason": f"监测期为{period[1] if period else '未知'}，与本轮{period_label}不一致；"
                              f"前一月同站记录不能替代本轮验收",
                })
        return {
            "ok": True,
            "sea_area": sea_area,
            "period": period_label,
            "period_key": period_key,
            "stations": stations,
            "eligible": eligible,
            "excluded": excluded,
            "generated_at": now_iso(),
        }

    # ── 申请创建（审核员一次性整单提交，不勾站点）──────────────

    def _next_app_id(self, apps: list[dict[str, Any]]) -> int:
        return max((int(a.get("id", 0)) for a in apps), default=0) + 1

    def _find_report(self, report_id: int | None, sea_area: str, period_label: str) -> dict[str, Any] | None:
        if report_id is not None:
            return store.find("assessment_report", int(report_id))
        for report in store.rows("assessment_report"):
            if str(report.get("评价海域", "")).strip() == sea_area and period_label in str(report.get("监测周期", "")):
                return report
        return None

    def _make_sheet(self, code: str, app: dict[str, Any]) -> dict[str, Any]:
        return {
            "提交单号": f"HSD-{code}",
            "申请单号": code,
            "标题": f"{app['海域']}（{ '、'.join(i['station'] for i in app['范围']) }）{app['监测周期']}多站合审提交单",
            "海域": app["海域"],
            "监测周期": app["监测周期"],
            "编制人": app.get("编制人", ""),
            "审核员": app.get("审核员", ""),
            "范围规则": "同一海域 + 同一监测期，服务端推导，整单一次提交，不另勾站点",
            "站点范围": [
                {
                    "站点": item["station"],
                    "评估记录id": item["assessment_id"],
                    "Shannon指数": item["shannon"],
                    "评估版本": item["assessment_version"],
                    "完整评估": item["complete"],
                }
                for item in app["范围"]
            ],
            "实际进入初审范围": [],
            "初审受理": None,
            "生成时间": app["创建时间"],
        }

    def create_application(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str]:
        code = str(payload.get("code") or "").strip() or f"JR-{datetime.now().strftime('%Y%m%d%H%M%S')}"
        sea_area = str(payload.get("sea_area") or "").strip()
        period_raw = str(payload.get("period") or "").strip()
        preview = self.scope_preview(sea_area, period_raw)
        if not preview.get("ok"):
            return None, preview["message"]
        if not sea_area:
            return None, "请选择合审海区"
        if not preview["eligible"]:
            return None, (f"海区「{sea_area}」在{preview['period']}没有可合审的站点评估；"
                          f"其他监测期的同站记录不能替代本轮验收")

        with store.edit(MODULE):
            apps = self._apps()
            existing = self.get_application(code)
            if existing is not None:
                # 同单号重复提交：幂等返回原申请，绝不再建一份。
                return existing, f"合审申请 {code} 已存在，已返回原申请（请勿重复发起）"
            report = self._find_report(payload.get("report_id"), sea_area, preview["period"])
            if report is None and payload.get("report_id") is not None:
                return None, f"评价报告 {payload.get('report_id')} 不存在"
            # 同一报告 + 同一海区周期已有原申请时，禁止另起新单，引导继续原单。
            if report is not None:
                for other in apps:
                    if other.get("report_id") == report.get("id") and other.get("海域") == sea_area \
                            and other.get("周期键") == preview["period_key"]:
                        return None, (f"报告「{report.get('报告标题')}」已有原合审申请 "
                                      f"{other.get('申请单号')}，请在报告详情页从原申请继续提交，不能重复发起")

            preparer = str(payload.get("preparer") or "").strip() or (report.get("编制人", "") if report else "")
            app = {
                "id": self._next_app_id(apps),
                "申请单号": code,
                "合审类型": "多站合审",
                "标题": f"{sea_area}{preview['period']}多站合审申请（{ '、'.join(i['station'] for i in preview['eligible']) }）",
                "海域": sea_area,
                "监测周期": preview["period"],
                "周期键": preview["period_key"],
                "审核员": str(payload.get("reviewer") or "审核员").strip(),
                "编制人": str(preparer or "").strip(),
                "report_id": report.get("id") if report else payload.get("report_id"),
                "report_title": report.get("报告标题") if report else None,
                "状态": STATUS_SENT,
                "提交次数": 1,
                "继续次数": 0,
                "创建时间": now_iso(),
                "更新时间": now_iso(),
                "备注": str(payload.get("remark") or ""),
                "范围": [],
                "排除记录": preview["excluded"],
                "来源": [],
                "回执": [],
                "材料版本链": {item["station"]: [] for item in preview["eligible"]},
                "事件日志": [],
            }
            for view in preview["eligible"]:
                snapshot = self._snapshot_item(view, reason="审核员提交合审申请时的整份评估材料")
                app["范围"].append(snapshot)
                app["材料版本链"][view["station"]].append(self._material_version_entry(snapshot))
            app["提交单"] = self._make_sheet(code, app)
            self._rebuild_sources(app)
            self._log(app, "提交合审申请", app["审核员"],
                      f"整单一次提交，范围：{'、'.join(i['station'] for i in app['范围'])}；"
                      f"已排除监测期不符记录 {len(app['排除记录'])} 条")
            apps.append(app)
            linked_report_id = report.get("id") if report else None

        # 合审申请已提交落库后，再把单号回写到报告档案（独立事务，避免跨模块写锁）。
        if linked_report_id is not None:
            with store.edit("assessment_report"):
                linked = store.find("assessment_report", linked_report_id)
                if linked is not None:
                    linked["合审申请单号"] = code
                    linked["合审提交单号"] = f"HSD-{code}"
        return app, f"多站合审申请 {code} 已发出，合审提交单 HSD-{code} 已生成"

    def _snapshot_item(self, view: dict[str, Any], *, reason: str) -> dict[str, Any]:
        """把一整条完整评估冻结为合审材料快照（指数+物种指纹+版本同体）。"""
        return {
            "station": view["station"],
            "station_id": None,
            "assessment_id": view["assessment_id"],
            "assessment_version": view["assessment_version"],
            "material_version": view["assessment_version"],
            "shannon": view["shannon"],
            "shannon_value": view["shannon_value"],
            "simpson": view["simpson"],
            "richness": view["richness"],
            "evenness": view["evenness"],
            "assessor": view["assessor"],
            "assess_date": view["assess_date"],
            "remark": view["remark"],
            "status": view["status"],
            "complete": view["complete"],
            "missing_fields": view["missing_fields"],
            "species_fingerprint": view["species_fingerprint"],
            "benthos_groups": view["benthos_groups"],
            "snapshot_at": now_iso(),
            "snapshot_reason": reason,
            "receipt_no": None,
        }

    @staticmethod
    def _material_version_entry(snapshot: dict[str, Any]) -> dict[str, Any]:
        return {
            "material_version": snapshot["material_version"],
            "assessment_version": snapshot["assessment_version"],
            "shannon": snapshot["shannon"],
            "richness": snapshot["richness"],
            "species_fingerprint": snapshot["species_fingerprint"],
            "benthos_count": len(snapshot.get("benthos_groups", [])),
            "at": snapshot["snapshot_at"],
            "reason": snapshot.get("snapshot_reason", ""),
        }

    def _log(self, app: dict[str, Any], action: str, actor: str, detail: str,
             changes: list[dict[str, Any]] | None = None) -> None:
        app.setdefault("事件日志", []).append({
            "时间": now_iso(), "动作": action, "操作人": actor or "",
            "详情": detail, "变更": changes or [],
        })
        app["更新时间"] = now_iso()

    def _rebuild_sources(self, app: dict[str, Any]) -> None:
        """报告来源栏按 (申请单号, 站点) upsert，保证同一原单重提不产生重复站点行。"""
        sources = {
            (s.get("申请单号"), s.get("站点")): s
            for s in app.get("来源", [])
        }
        receipts_by_station = {r.get("站点"): r for r in app.get("回执", [])}
        for item in app["范围"]:
            key = (app["申请单号"], item["station"])
            receipt = receipts_by_station.get(item["station"])
            sources[key] = {
                "report_id": app.get("report_id"),
                "report_title": app.get("report_title"),
                "申请单号": app["申请单号"],
                "合审单号": app.get("提交单", {}).get("提交单号", f"HSD-{app['申请单号']}"),
                "站点": item["station"],
                "海域": app["海域"],
                "监测周期": app["监测周期"],
                "评估记录id": item["assessment_id"],
                "Shannon指数": item["shannon"],
                "评估版本": item["assessment_version"],
                "物种丰富度": item["richness"],
                "评估人": item["assessor"],
                "受理方式": receipt.get("受理方式") if receipt else "待初审",
                "回执号": receipt.get("回执号") if receipt else None,
                "回执状态": receipt.get("状态") if receipt else None,
                "更新时间": now_iso(),
            }
        app["来源"] = list(sources.values())

    # ── 版本比对（合审材料 vs 工作台当前评估）────────────────

    def drift_for_item(self, app: dict[str, Any], item: dict[str, Any]) -> dict[str, Any]:
        current = self._station_current_view(
            item["station"], app["海域"], app["周期键"], app["监测周期"])
        if current is None:
            return {"drift": True, "changes": [{"field": "评估记录", "from": item["assessment_id"], "to": None,
                                                  "note": "工作台本轮评估已不存在"}], "current": None}
        changes = []
        compare_fields = [
            ("shannon", "Shannon指数"), ("assessment_version", "评估版本"),
            ("richness", "物种丰富度"), ("simpson", "Simpson指数"),
            ("evenness", "均匀度指数"), ("assessor", "评估人"), ("assess_date", "评估日期"),
            ("species_fingerprint", "底栖物种材料指纹"),
        ]
        for key, label in compare_fields:
            old = item.get(key)
            new = current.get(key)
            if str(old or "") != str(new or ""):
                changes.append({"field": label, "from": old, "to": new})
        return {"drift": bool(changes), "changes": changes, "current": current}

    def application_detail(self, code: str) -> dict[str, Any] | None:
        app = self.get_application(code)
        if app is None:
            return None
        detail = dict(app)
        scope = []
        for item in app["范围"]:
            drift = self.drift_for_item(app, item)
            enriched = dict(item)
            enriched["drift"] = drift["drift"]
            enriched["drift_changes"] = drift["changes"]
            enriched["workbench"] = drift["current"]
            receipt = next((r for r in app.get("回执", []) if r.get("站点") == item["station"]), None)
            enriched["receipt"] = receipt
            scope.append(enriched)
        detail["范围"] = scope
        detail["来源"] = app.get("来源", [])
        return detail

    # ── 分站初审回执（北站可先取得“可继续审”回执）─────────────

    def accept_station(self, code: str, station: str, actor: str | None = None,
                       note: str | None = None) -> tuple[dict[str, Any] | None, str]:
        app = self.get_application(code)
        if app is None:
            return None, f"合审申请 {code} 不存在"
        item = next((i for i in app["范围"] if i["station"] == station), None)
        if item is None:
            return None, f"站点「{station}」不在 {code} 的合审范围（同一海域、同一监测期）内"
        drift = self.drift_for_item(app, item)
        current = drift.get("current") or {}
        if drift["drift"]:
            fields = "、".join(c["field"] for c in drift["changes"])
            return None, (f"站点「{station}」的合审材料与工作台当前版本不一致（{fields}）；"
                          f"请先在工作台完成整条评估更正，再从报告详情页对原申请 {code} 继续提交，"
                          f"不能拼合新旧版本")
        if not item.get("complete", True):
            return None, f"站点「{station}」的评估不是完整实际评估，缺少：{'、'.join(item.get('missing_fields') or [])}"
        actor = (actor or app.get("审核员") or "审核员").strip()
        with store.edit(MODULE):
            app = self.get_application(code)
            item = next(i for i in app["范围"] if i["station"] == station)
            existing = next((r for r in app["回执"]
                             if r.get("站点") == station and r.get("受理方式") == "站点初审"), None)
            if existing is not None and existing.get("状态") == RECEIPT_READY:
                return app, f"站点「{station}」已有可继续审回执 {existing['回执号']}"
            seq = sum(1 for r in app["回执"] if r.get("站点") == station) + 1
            receipt_no = f"HZ-{code}-{station}-{seq:02d}"
            receipt = {
                "回执号": receipt_no,
                "申请单号": code,
                "合审单号": app["提交单"]["提交单号"],
                "站点": station,
                "海域": app["海域"],
                "监测周期": app["监测周期"],
                "受理方式": "站点初审",
                "受理范围": f"仅{station}",
                "评估记录id": item["assessment_id"],
                "Shannon指数": item["shannon"],
                "评估版本": item["assessment_version"],
                "状态": RECEIPT_READY,
                "可继续审": True,
                "经办人": actor,
                "签发时间": now_iso(),
                "备注": note or "已确认站点的完整实际评估，先出分站初审回执，可继续复核",
            }
            app["回执"].append(receipt)
            item["receipt_no"] = receipt_no
            if app["状态"] == STATUS_SENT:
                app["状态"] = STATUS_STATION_ACCEPTED
            self._rebuild_sources(app)
            self._refresh_sheet_scope(app)
            self._log(app, "分站初审受理", actor,
                      f"为{station}签发可继续审回执 {receipt_no}，本次初审仅覆盖{station}")
            return app, f"已为{station}签发回执 {receipt_no}（状态：{RECEIPT_READY}，仅覆盖该站）"

    # ── 原单继续提交（南站更正后，从报告详情页回到原申请）──────

    def continue_application(self, code: str, actor: str | None = None,
                            note: str | None = None) -> tuple[dict[str, Any] | None, str]:
        app = self.get_application(code)
        if app is None:
            return None, f"合审申请 {code} 不存在"
        actor = (actor or app.get("编制人") or "编制人").strip()
        preview = self.scope_preview(app["海域"], app["周期键"])
        if not preview.get("ok"):
            return None, preview.get("message", "范围重新推导失败")
        fresh_stations = {v["station"] for v in preview["eligible"]}
        old_stations = {i["station"] for i in app["范围"]}
        if fresh_stations != old_stations:
            return None, (f"继续提交的范围与原单不一致：原单站点 {sorted(old_stations)}，"
                          f"当前同海域同监测期站点 {sorted(fresh_stations)}；请核对海区与监测期")

        changes_log: list[dict[str, Any]] = []
        with store.edit(MODULE):
            app = self.get_application(code)
            fresh_by_station = {v["station"]: v for v in preview["eligible"]}
            new_scope = []
            for item in app["范围"]:
                view = fresh_by_station[item["station"]]
                old_snapshot = dict(item)
                new_snapshot = self._snapshot_item(
                    view, reason=note or "站点评估更正后，在原合审申请上继续提交的完整新材料")
                # 保留已签发回执关联
                new_snapshot["receipt_no"] = item.get("receipt_no")
                diff = []
                for key, label in [("shannon", "Shannon指数"), ("assessment_version", "评估版本"),
                                   ("richness", "物种丰富度"), ("species_fingerprint", "底栖物种材料指纹"),
                                   ("simpson", "Simpson指数")]:
                    if str(old_snapshot.get(key) or "") != str(new_snapshot.get(key) or ""):
                        diff.append({"field": label, "from": old_snapshot.get(key), "to": new_snapshot.get(key)})
                if diff:
                    changes_log.append({"station": item["station"], "changes": diff})
                    chain = app["材料版本链"].setdefault(item["station"], [])
                    chain.append(self._material_version_entry(new_snapshot))
                elif not app["材料版本链"].get(item["station"]):
                    app["材料版本链"][item["station"]] = [self._material_version_entry(new_snapshot)]
                new_scope.append(new_snapshot)
            app["范围"] = new_scope
            app["继续次数"] = int(app.get("继续次数", 0)) + 1
            app["状态"] = STATUS_SHEET_ACCEPTED

            # 按合审提交单整体受理本轮初审：为缺少回执的站点签发整单受理回执，
            # 已有的分站回执保留并标记被整单覆盖。
            accepted_at = now_iso()
            scope_names = [i["station"] for i in app["范围"]]
            for item in app["范围"]:
                station = item["station"]
                receipt = next((r for r in app["回执"] if r.get("站点") == station), None)
                if receipt is None:
                    seq = sum(1 for r in app["回执"] if r.get("站点") == station) + 1
                    receipt_no = f"HZ-{code}-{station}-{seq:02d}"
                    receipt = {
                        "回执号": receipt_no,
                        "申请单号": code,
                        "合审单号": app["提交单"]["提交单号"],
                        "站点": station,
                        "海域": app["海域"],
                        "监测周期": app["监测周期"],
                        "受理方式": "合审单整体受理",
                        "受理范围": "、".join(scope_names),
                        "评估记录id": item["assessment_id"],
                        "Shannon指数": item["shannon"],
                        "评估版本": item["assessment_version"],
                        "状态": RECEIPT_READY,
                        "可继续审": True,
                        "经办人": actor,
                        "签发时间": accepted_at,
                        "备注": "原单继续提交后按合审提交单整体受理初审",
                    }
                    app["回执"].append(receipt)
                    item["receipt_no"] = receipt_no
                else:
                    receipt["合审覆盖"] = True
                    receipt["整单受理时间"] = accepted_at
            app["提交单"]["初审受理"] = {
                "方式": "合审单整体受理",
                "状态": "已受理·进入初审",
                "范围站点": scope_names,
                "受理时间": accepted_at,
                "经办人": actor,
                "说明": "编制人在报告详情页对已发出的原合审申请点一次继续提交；"
                        "范围以合审提交单为准，未另勾站点；材料按更正后的整条评估版本替换，未拼合新旧版本",
            }
            self._refresh_sheet_scope(app)
            self._rebuild_sources(app)
            self._log(app, "继续提交原合审申请", actor,
                      f"复用原单 {code} 继续提交（第 {app['继续次数']} 次续提），"
                      f"按合审单整体受理初审，实际进入初审范围：{'、'.join(scope_names)}",
                      changes=changes_log)
            return app, (f"已在原申请 {code} 上继续提交：{ '、'.join(scope_names) } "
                         f"按合审提交单整体进入初审；报告来源已按原单去重更新")

    def accept_sheet(self, code: str, actor: str | None = None,
                     note: str | None = None) -> tuple[dict[str, Any] | None, str]:
        """不经过更正续提，直接按合审单整体受理（所有站点材料一致且完整时可用）。"""
        app = self.get_application(code)
        if app is None:
            return None, f"合审申请 {code} 不存在"
        for item in app["范围"]:
            drift = self.drift_for_item(app, item)
            if drift["drift"]:
                return None, f"站点「{item['station']}」材料与工作台版本不一致，需先更正并在原单继续提交"
        return self.continue_application(code, actor=actor or app.get("审核员"),
                                         note=note or "按合审提交单整体受理初审")

    def _refresh_sheet_scope(self, app: dict[str, Any]) -> None:
        receipts_by_station = {r.get("站点"): r for r in app.get("回执", [])}
        rows = []
        for item in app["范围"]:
            receipt = receipts_by_station.get(item["station"])
            rows.append({
                "站点": item["station"],
                "Shannon指数": item["shannon"],
                "评估版本": item["assessment_version"],
                "受理方式": receipt.get("受理方式") if receipt else "未受理",
                "回执号": receipt.get("回执号") if receipt else None,
                "回执状态": receipt.get("状态") if receipt else None,
            })
        app["提交单"]["实际进入初审范围"] = rows

    # ── 报告详情聚合（来源栏 + 提交单 + 原申请 + 回执）─────────

    def report_detail(self, report_id: int) -> dict[str, Any] | None:
        report = store.find("assessment_report", int(report_id))
        if report is None:
            return None
        apps = self.list_applications(report_id=int(report_id))
        # 来源栏：跨该报告的所有原单来源按站点去重，保留最近更新的一条；
        # 正常流程下一份报告只有一个原合审单。
        sources_by_station: dict[str, dict[str, Any]] = {}
        for app in sorted(apps, key=lambda a: a.get("更新时间", "")):
            for src in app.get("来源", []):
                sources_by_station[src["站点"]] = src
        sources = list(sources_by_station.values())
        station_counts: dict[str, int] = {}
        for app in apps:
            for src in app.get("来源", []):
                station_counts[src["站点"]] = station_counts.get(src["站点"], 0) + 1
        receipts = [r for app in apps for r in app.get("回执", [])]
        return {
            "report": report,
            "sources": sources,
            "source_station_counts": station_counts,
            "source_duplicates": {k: v for k, v in station_counts.items() if v > 1},
            "applications": [self.application_detail(a["申请单号"]) for a in apps],
            "receipts": receipts,
        }


joint_review_service = JointReviewService()
