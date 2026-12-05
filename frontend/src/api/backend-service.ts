import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type {
  ActionResult,
  EntryRow,
  OverviewResult,
  PageResult,
  ReceiptView,
  TakeoverReport,
} from '@/data/types'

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

/** 查询方案当前可独立结清的合格回执，以及撤回后等待重新领用的待复核范围。 */
export async function loadReceipts(repairId: number): Promise<ReceiptView> {
  const response = await request(`/api/repair/${repairId}/receipts`)
  if (!response.ok) throw new Error('合格回执读取失败')
  return await response.json()
}

/** 分项办结：按实地回执核验确切施工范围后结清，结果只落到养护方案清单。 */
export async function settleSubitem(
  repairId: number,
  payload: { receipt_no: string; scope: string; subitem: string },
): Promise<ActionResult> {
  const response = await request(`/api/repair/${repairId}/settle`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return await response.json()
}

/** 新版接管：对已受理未生效的验收签字/撤回按当前候选状态统一办结。 */
export async function takeoverAcceptance(): Promise<TakeoverReport> {
  const response = await request('/api/repair/accept-takeover', { method: 'POST' })
  if (!response.ok) throw new Error('统一接管办结失败')
  return await response.json()
}
