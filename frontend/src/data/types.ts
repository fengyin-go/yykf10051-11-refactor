/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
  /** 养护方案新增的分项办结入口：按完工验收实地回执核验施工范围。 */
  settlement?: boolean
}

export type Receipt = {
  回执编号: string
  验收编号: string
  验收记录ID?: number
  养护方案: string
  施工范围: string
  回执状态: string
}

export type ReviewScope = {
  验收编号: string
  养护方案: string
  施工范围: string
  回执编号: string
  复核状态: string
}

export type ReceiptView = {
  方案编号: string
  合格回执: Receipt[]
  待复核范围: ReviewScope[]
}

export type TakeoverReport = {
  ok: boolean
  message: string
  effective: { 验收编号: string; 回执编号: string; 施工范围: string; 办结结论: string }[]
  pending_review: ReviewScope[]
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
