<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button
          v-if="meta.key === 'repair'"
          class="btn"
          data-testid="accept-takeover"
          type="button"
          :disabled="takingOver"
          @click="runTakeover"
        >
          {{ takingOver ? '统一办结中…' : '接管已受理验收' }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <div class="table-scroll"><table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th v-if="meta.key === 'accept'">实地回执</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td v-if="meta.key === 'accept'" data-testid="receipt-cell">
            <template v-if="row['回执编号']">
              {{ row['回执编号'] }}（{{ row['回执状态'] }}）
            </template>
            <span v-else>—</span>
          </td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <button
              v-if="meta.settlement"
              class="link"
              type="button"
              :data-testid="`settle-${row.id}`"
              @click="openSettle(row)"
            >
              分项办结
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2 + (meta.key === 'accept' ? 1 : 0)" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table></div>

    <section v-if="meta.settlement" class="receipt-panel" data-testid="receipt-panel">
      <h3>实地回执与待复核范围</h3>
      <p class="page-desc">实际验收凭据只能用于相关方案和原工程范围；撤回后尚未使用的凭据不能办新的分项结清。</p>
      <div class="table-scroll"><table class="data-table">
        <thead>
          <tr>
            <th>回执编号</th>
            <th>原验收编号</th>
            <th>施工范围</th>
            <th>回执状态</th>
            <th>用途</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="receipt in receiptView.合格回执" :key="receipt.回执编号" :data-testid="`receipt-${receipt.回执编号}`">
            <td>{{ receipt.回执编号 }}</td>
            <td>{{ receipt.验收编号 }}</td>
            <td>{{ receipt.施工范围 }}</td>
            <td>{{ receipt.回执状态 }}</td>
            <td>可独立结清</td>
          </tr>
          <tr v-for="scope in receiptView.待复核范围" :key="`review-${scope.验收编号}-${scope.回执编号}`" :data-testid="`review-${scope.验收编号}`">
            <td>{{ scope.回执编号 || '—' }}</td>
            <td>{{ scope.验收编号 }}</td>
            <td>{{ scope.施工范围 }}</td>
            <td>已撤回</td>
            <td>{{ scope.复核状态 }}，等待重新领用</td>
          </tr>
          <tr v-if="!receiptView.合格回执.length && !receiptView.待复核范围.length">
            <td colspan="5" class="empty-state">暂无可查回执</td>
          </tr>
        </tbody>
      </table></div>
    </section>

    <div v-if="settleTarget" class="modal-backdrop" data-testid="settle-modal">
      <form class="modal" @submit.prevent="submitSettle">
        <h3>分项办结 · {{ settleTarget['方案编号'] }}</h3>
        <p class="page-desc">按回执确认的确切施工范围办结，范围或凭据不符将被拒绝。</p>
        <label class="create-field">
          <span>回执编号</span>
          <input v-model="settleForm.receipt_no" data-testid="settle-receipt-no" required />
        </label>
        <label class="create-field">
          <span>施工范围（须与回执一致）</span>
          <input v-model="settleForm.scope" data-testid="settle-scope" required />
        </label>
        <label class="create-field">
          <span>分项名称</span>
          <input v-model="settleForm.subitem" data-testid="settle-subitem" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="settleTarget = null">取消</button>
          <button class="btn primary" data-testid="submit-settle" type="submit" :disabled="settling">
            {{ settling ? '办结中…' : '确认办结' }}
          </button>
        </div>
      </form>
    </div>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" :required="meta.fields.slice(0, 3).includes(field)" />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="noticeMessage" class="notice-text">{{ noticeMessage }}</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  createEntry,
  downloadEntries,
  listEntries,
  loadReceipts,
  moduleMeta,
  runAction as applyAction,
  settleSubitem,
  takeoverAcceptance,
} from '@/api/backend-service'
import type { EntryRow, ReceiptView } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const takingOver = ref(false)
const settling = ref(false)
const noticeMessage = ref('')
const settleTarget = ref<EntryRow | null>(null)
const settleForm = ref({ receipt_no: '', scope: '', subitem: '' })
const emptyReceiptView: ReceiptView = { 方案编号: '', 合格回执: [], 待复核范围: [] }
const receiptView = ref<ReceiptView>({ ...emptyReceiptView })
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === (meta.statuses.includes('已确认') ? '已确认' : meta.statuses[meta.statuses.length - 1])).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function reloadReceipts() {
  if (!meta.settlement) return
  // 汇总所有方案视角的合格回执与待复核范围，供养护页面统一核验。
  const merged: ReceiptView = { 方案编号: '', 合格回执: [], 待复核范围: [] }
  for (const row of rows.value) {
    try {
      const view = await loadReceipts(Number(row.id))
      merged.合格回执.push(...view.合格回执)
      for (const scope of view.待复核范围) {
        const duplicated = merged.待复核范围.some(
          (item) => item.验收编号 === scope.验收编号 && item.回执编号 === scope.回执编号,
        )
        if (!duplicated) merged.待复核范围.push(scope)
      }
    } catch {
      // 单条方案回执读取失败不阻断清单，页脚保留通用错误提示。
    }
  }
  receiptView.value = merged
}

function openSettle(row: EntryRow) {
  settleTarget.value = row
  settleForm.value = { receipt_no: '', scope: '', subitem: '' }
  errorMessage.value = ''
}

async function submitSettle() {
  if (!settleTarget.value) return
  settling.value = true
  errorMessage.value = ''
  try {
    const result = await settleSubitem(Number(settleTarget.value.id), { ...settleForm.value })
    if (!result.ok) throw new Error(result.message)
    settleTarget.value = null
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '分项办结失败'
  } finally {
    settling.value = false
  }
}

async function runTakeover() {
  takingOver.value = true
  errorMessage.value = ''
  noticeMessage.value = ''
  try {
    const report = await takeoverAcceptance()
    await reload()
    const effective = report.effective.length
    const reviewing = report.pending_review.length
    noticeMessage.value = `统一办结完成：生效回执 ${effective} 笔，待复核范围 ${reviewing} 项`
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '统一接管办结失败'
  } finally {
    takingOver.value = false
  }
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

let requestNumber = 0
async function reload() {
  const current = ++requestNumber
  errorMessage.value = ''
  noticeMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    if (current !== requestNumber) return
    rows.value = payload.items
    total.value = payload.total
    await reloadReceipts()
  } catch (error) {
    if (current === requestNumber) errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
