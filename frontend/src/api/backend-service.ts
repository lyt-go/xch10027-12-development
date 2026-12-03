import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

/** 更正已有记录（生物多样性指数更正会在后端生成新版本与修订历史） */
export async function updateEntry(
  key: string,
  id: number,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}`, {
    method: 'PUT',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

// ── 多站合审 ────────────────────────────────────────────────

export async function loadJointOptions(): Promise<any> {
  const response = await request('/api/joint-review/options')
  if (!response.ok) throw new Error('合审选项读取失败')
  return await response.json()
}

export async function previewJointScope(seaArea: string, period: string): Promise<any> {
  const query = new URLSearchParams({ sea_area: seaArea, period })
  const response = await request(`/api/joint-review/scope?${query}`)
  const result = await response.json()
  if (!response.ok || result.ok === false) throw new Error(result.detail || result.message || '合审范围核对失败')
  return result
}

export async function createJointApplication(payload: Record<string, unknown>): Promise<any> {
  const response = await request('/api/joint-review/applications', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return await response.json()
}

export async function listJointApplications(reportId?: number): Promise<any> {
  const query = reportId ? `?report_id=${reportId}` : ''
  const response = await request(`/api/joint-review/applications${query}`)
  if (!response.ok) throw new Error('合审申请列表读取失败')
  return await response.json()
}

export async function getJointApplication(code: string): Promise<any> {
  const response = await request(`/api/joint-review/applications/${encodeURIComponent(code)}`)
  if (!response.ok) throw new Error('合审申请详情读取失败')
  return await response.json()
}

export async function acceptJointStation(
  code: string,
  station: string,
  actor?: string,
  note?: string,
): Promise<any> {
  const response = await request(`/api/joint-review/applications/${encodeURIComponent(code)}/accept`, {
    method: 'POST',
    body: JSON.stringify({ mode: 'station', station, actor, note }),
  })
  return await response.json()
}

export async function continueJointApplication(
  code: string,
  actor?: string,
  note?: string,
): Promise<any> {
  const response = await request(`/api/joint-review/applications/${encodeURIComponent(code)}/continue`, {
    method: 'POST',
    body: JSON.stringify({ actor, note }),
  })
  return await response.json()
}

export async function getReportJointDetail(reportId: number | string): Promise<any> {
  const response = await request(`/api/joint-review/reports/${reportId}/detail`)
  if (!response.ok) throw new Error('报告合审详情读取失败')
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

/** 海洋数据总览看板 */
export async function loadDashboard(): Promise<any> {
  const response = await request('/api/analysis/dashboard')
  if (!response.ok) throw new Error('数据看板读取失败')
  return await response.json()
}

/** 站点地图数据 */
export async function loadStationMap(): Promise<any> {
  const response = await request('/api/analysis/station-map')
  if (!response.ok) throw new Error('站点地图读取失败')
  return await response.json()
}

/** 赤潮预警面板 */
export async function loadRedTidePanel(): Promise<any> {
  const response = await request('/api/analysis/red-tide-panel')
  if (!response.ok) throw new Error('赤潮预警数据读取失败')
  return await response.json()
}

/** 跨模块数据链路查询 */
export async function loadCrossChain(endpoint: string, param: string): Promise<any> {
  const response = await request(`/api/analysis/chain/${endpoint}?${param}`)
  if (!response.ok) throw new Error('数据链路查询失败')
  return await response.json()
}

/** 设备与校准状态 */
export async function loadEquipmentStatus(): Promise<any> {
  const response = await request('/api/analysis/equipment-status')
  if (!response.ok) throw new Error('设备状态读取失败')
  return await response.json()
}

/** 栖息地总览 */
export async function loadHabitatOverview(): Promise<any> {
  const response = await request('/api/analysis/habitat-overview')
  if (!response.ok) throw new Error('栖息地数据读取失败')
  return await response.json()
}