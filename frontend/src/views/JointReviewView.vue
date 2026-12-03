<template>
  <section class="page joint-page" data-testid="joint-review-page">
    <header class="page-head">
      <div>
        <h2>多站合审</h2>
        <p class="page-desc">
          负责同一海域的编制人从评价报告领取合审提交单继续办理；审核员按「所选海区 + 同一监测期」整单提交，
          不另勾站点。前一月同站记录不能替代本轮验收；站点结论必须是一份完整实际评估，新旧版本不拼合；
          原合审申请只对应一个单号，继续提交复用原单，报告来源栏不重复。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/assessment_report">去评价报告列表</RouterLink>
      </div>
    </header>

    <div v-if="message" class="joint-message" :class="message.kind" data-testid="joint-message">
      {{ message.text }}
    </div>

    <!-- 发起合审：海区 + 监测期 推导范围，整单一次提交 -->
    <form class="joint-card" data-testid="joint-create-form" @submit.prevent="submitApplication">
      <h3 class="card-title">① 提交多站合审申请（审核员）</h3>
      <div class="joint-form-grid">
        <label class="joint-field">
          <span>合审申请单号</span>
          <input v-model="form.code" data-testid="joint-code" placeholder="留空自动生成，场景单号如 bio_m22" />
        </label>
        <label class="joint-field">
          <span>所选海区</span>
          <select v-model="form.seaArea" data-testid="joint-sea-area" @change="onAreaChange">
            <option value="" disabled>请选择海区</option>
            <option v-for="area in areaOptions" :key="area.sea_area" :value="area.sea_area">
              {{ area.sea_area }}（{{ area.stations.join('、') }}）
            </option>
          </select>
        </label>
        <label class="joint-field">
          <span>同一监测期</span>
          <select v-model="form.period" data-testid="joint-period">
            <option value="" disabled>请选择监测期</option>
            <option v-for="period in periodOptions" :key="period" :value="period">{{ period }}</option>
          </select>
        </label>
        <label class="joint-field">
          <span>审核员</span>
          <input v-model="form.reviewer" data-testid="joint-reviewer" />
        </label>
        <label class="joint-field">
          <span>编制人（同一海域）</span>
          <input v-model="form.preparer" data-testid="joint-preparer" />
        </label>
        <label class="joint-field">
          <span>关联评价报告 id（可选）</span>
          <input v-model="form.reportId" data-testid="joint-report-id" placeholder="如 5" inputmode="numeric" />
        </label>
      </div>
      <div class="joint-form-actions">
        <button class="btn" type="button" data-testid="preview-scope" :disabled="busy === 'preview'" @click="previewScope">
          核对本次合审范围
        </button>
        <button class="btn primary" type="submit" data-testid="submit-joint-application" :disabled="busy === 'submit'">
          {{ busy === 'submit' ? '提交中…' : '提交合审申请（整单一次提交）' }}
        </button>
      </div>

      <div v-if="scope" class="scope-box" data-testid="joint-scope-box">
        <h4>
          范围核对：{{ scope.sea_area }} · {{ scope.period }}
          <span class="scope-count">合格站点 {{ scope.eligible.length }} 个</span>
        </h4>
        <table class="data-table" data-testid="joint-scope-table">
          <thead>
            <tr>
              <th>站点</th><th>评估记录</th><th>Shannon（本轮）</th><th>版本</th>
              <th>完整评估</th><th>底栖物种组</th><th>评估人</th><th>评估日期</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in scope.eligible" :key="item.assessment_id" :data-testid="`scope-station-${item.station}`">
              <td><strong>{{ item.station }}</strong></td>
              <td>#{{ item.assessment_id }}</td>
              <td class="idx-value">{{ item.shannon }}</td>
              <td>{{ item.assessment_version }}</td>
              <td>
                <span :class="['tag', item.complete ? 'tag-green' : 'tag-red']">
                  {{ item.complete ? '完整' : `缺${item.missing_fields.join('、')}` }}
                </span>
              </td>
              <td>{{ item.benthos_groups.length }} 组</td>
              <td>{{ item.assessor }}</td>
              <td>{{ item.assess_date }}</td>
            </tr>
          </tbody>
        </table>
        <div v-if="scope.excluded.length" class="excluded-box" data-testid="joint-excluded">
          <strong>已排除的异期记录（不能替本轮验收）：</strong>
          <ul>
            <li v-for="(ex, idx) in scope.excluded" :key="idx">
              {{ ex.station }} · #{{ ex.assessment_id }} · {{ ex.period_label }} · Shannon {{ ex.shannon }}
              —— {{ ex.reason }}
            </li>
          </ul>
        </div>
      </div>
    </form>

    <!-- 已发出的原合审申请 -->
    <div class="joint-card" data-testid="application-list-card">
      <h3 class="card-title">② 合审申请与合审提交单</h3>
      <table class="data-table" data-testid="application-list">
        <thead>
          <tr>
            <th>申请单号</th><th>合审提交单</th><th>海域</th><th>监测期</th>
            <th>站点范围</th><th>审核员</th><th>编制人</th><th>状态</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="app in apps" :key="app.id" :data-testid="`application-row-${app.申请单号}`">
            <td><strong>{{ app.申请单号 }}</strong></td>
            <td>{{ app.提交单?.提交单号 }}</td>
            <td>{{ app.海域 }}</td>
            <td>{{ app.监测周期 }}</td>
            <td>{{ (app.范围 || []).map((i: any) => i.station).join('、') }}</td>
            <td>{{ app.审核员 }}</td>
            <td>{{ app.编制人 }}</td>
            <td><span class="tag tag-blue">{{ app.状态 }}</span></td>
            <td class="row-actions">
              <button class="link" type="button" :data-testid="`open-${app.申请单号}`" @click="openDetail(app.申请单号)">
                打开提交单
              </button>
              <RouterLink v-if="app.report_id" class="link" :to="`/assessment_report/${app.report_id}`">报告详情页</RouterLink>
            </td>
          </tr>
          <tr v-if="!apps.length">
            <td colspan="9" class="empty-state">还没有合审申请，请先在上方核对范围并整单提交。</td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 申请详情 / 提交单 / 回执 / 版本对照 / 事件 -->
    <div v-if="detail" class="joint-card detail-card" data-testid="application-detail">
      <div class="detail-head">
        <div>
          <h3 class="card-title">③ 原合审申请 {{ detail.申请单号 }} · 合审提交单 {{ detail.提交单?.提交单号 }}</h3>
          <p class="detail-sub">{{ detail.title }}</p>
        </div>
        <span class="tag tag-blue big">{{ detail.状态 }}</span>
      </div>

      <div class="meta-grid">
        <div><span>海区</span><strong>{{ detail.海域 }}</strong></div>
        <div><span>监测期</span><strong>{{ detail.监测周期 }}</strong></div>
        <div><span>审核员</span><strong>{{ detail.审核员 }}</strong></div>
        <div><span>编制人</span><strong>{{ detail.编制人 }}</strong></div>
        <div><span>关联报告</span>
          <strong v-if="detail.report_id">
            <RouterLink class="link" :to="`/assessment_report/${detail.report_id}`">#{{ detail.report_id }} {{ detail.report_title }}</RouterLink>
          </strong>
          <strong v-else>未关联</strong>
        </div>
        <div><span>提交 / 续提</span><strong>原请求 {{ detail.提交次数 }} 次 · 继续 {{ detail.继续次数 }} 次</strong></div>
      </div>

      <h4 class="section-h">站点材料与工作台版本对照（整份评估快照，不拼合）</h4>
      <table class="data-table" data-testid="detail-scope-table">
        <thead>
          <tr>
            <th>站点</th><th>快照版本</th><th>快照 Shannon</th><th>工作台当前</th>
            <th>版本比对</th><th>底栖补报</th><th>回执</th><th>分站初审操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="item in detail.范围" :key="item.assessment_id" :data-testid="`detail-station-${item.station}`">
            <td><strong>{{ item.station }}</strong></td>
            <td>{{ item.assessment_version }}</td>
            <td class="idx-value">{{ item.shannon }}（{{ item.richness }}）</td>
            <td>
              <template v-if="item.workbench">
                <span class="idx-value">{{ item.workbench.shannon }}</span>
                / {{ item.workbench.assessment_version }}
                / {{ item.workbench.richness }}
              </template>
              <span v-else class="error-text">评估已缺失</span>
            </td>
            <td>
              <span :class="['tag', item.drift ? 'tag-red' : 'tag-green']" :data-testid="`drift-${item.station}`">
                {{ item.drift ? '版本不一致' : '一致' }}
              </span>
              <div v-if="item.drift && item.drift_changes?.length" class="diff-list">
                <div v-for="(c, ci) in item.drift_changes" :key="ci">
                  {{ c.field }}：{{ c.from ?? '—' }} → {{ c.to ?? '—' }}
                </div>
              </div>
            </td>
            <td>{{ item.benthos_groups?.length || 0 }} 组
              <span v-if="latestSupplement(item)" class="supplement-by">补报：{{ latestSupplement(item)?.调查人 }}</span>
            </td>
            <td>
              <span v-if="item.receipt" class="tag tag-green" :data-testid="`receipt-tag-${item.station}`">
                {{ item.receipt.回执号 }} · {{ item.receipt.状态 }}
              </span>
              <span v-else class="tag tag-gray">未出回执</span>
            </td>
            <td class="row-actions">
              <button
                v-if="!item.receipt || item.receipt.受理方式 === '站点初审'"
                class="link"
                type="button"
                :data-testid="`accept-station-${detail.申请单号}-${item.station}`"
                :disabled="busy === `accept-${item.station}`"
                @click="acceptStation(item.station)"
              >
                {{ item.receipt ? '刷新分站回执' : `为${item.station}出分站初审回执` }}
              </button>
            </td>
          </tr>
        </tbody>
      </table>

      <div v-if="detail.排除记录?.length" class="excluded-box">
        <strong>合审排除（异期同站记录）：</strong>
        <ul>
          <li v-for="(ex, idx) in detail.排除记录" :key="idx">{{ ex.station }} · {{ ex.period_label }} · Shannon {{ ex.shannon }}：{{ ex.reason }}</li>
        </ul>
      </div>

      <h4 class="section-h">回执（北站可先取得“可继续审”的分站回执）</h4>
      <table class="data-table" data-testid="receipt-table">
        <thead>
          <tr><th>回执号</th><th>站点</th><th>受理方式</th><th>受理范围</th><th>Shannon</th><th>版本</th><th>状态</th><th>经办人</th><th>签发时间</th></tr>
        </thead>
        <tbody>
          <tr v-for="r in detail.回执" :key="r.回执号" :data-testid="`receipt-${r.申请单号}-${r.站点}`">
            <td><strong>{{ r.回执号 }}</strong></td>
            <td>{{ r.站点 }}</td>
            <td>{{ r.受理方式 }}</td>
            <td>{{ r.受理范围 }}</td>
            <td class="idx-value">{{ r.Shannon指数 }}</td>
            <td>{{ r.评估版本 }}</td>
            <td><span class="tag tag-green receipt-ready">{{ r.状态 }}</span></td>
            <td>{{ r.经办人 }}</td>
            <td>{{ r.签发时间 }}</td>
          </tr>
          <tr v-if="!detail.回执.length"><td colspan="9" class="empty-state">尚未签发回执。</td></tr>
        </tbody>
      </table>

      <h4 class="section-h">合审提交单 · 实际进入初审的范围（编制人据此核对）</h4>
      <table class="data-table" data-testid="sheet-scope-table">
        <thead>
          <tr><th>站点</th><th>本轮 Shannon</th><th>评估版本</th><th>受理方式</th><th>回执号</th><th>回执状态</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in detail.提交单?.实际进入初审范围 || []" :key="row.站点">
            <td><strong>{{ row.站点 }}</strong></td>
            <td class="idx-value">{{ row.Shannon指数 }}</td>
            <td>{{ row.评估版本 }}</td>
            <td>{{ row.受理方式 }}</td>
            <td>{{ row.回执号 || '—' }}</td>
            <td><span :class="['tag', row.回执状态 === '可继续审' ? 'tag-green' : 'tag-gray']">{{ row.回执状态 || '待受理' }}</span></td>
          </tr>
          <tr v-if="!(detail.提交单?.实际进入初审范围 || []).length">
            <td colspan="6" class="empty-state">尚未受理初审；可先为材料一致的已确认站点签发分站回执，或在更正后继续原单整体受理。</td>
          </tr>
        </tbody>
      </table>
      <div v-if="detail.提交单?.初审受理" class="sheet-accept-box" data-testid="sheet-acceptance">
        <strong>整单初审受理：</strong>{{ detail.提交单.初审受理.方式 }} · {{ detail.提交单.初审受理.状态 }}
        （范围：{{ detail.提交单.初审受理.范围站点?.join('、') }}；经办人 {{ detail.提交单.初审受理.经办人 }}；{{ detail.提交单.初审受理.受理时间 }}）
        <p>{{ detail.提交单.初审受理.说明 }}</p>
      </div>

      <h4 class="section-h">材料版本链（更正留痕，不拼合）</h4>
      <div class="version-chain" data-testid="version-chain">
        <div v-for="(chain, station) in detail.材料版本链" :key="station" class="version-station">
          <strong>{{ station }}</strong>
          <ol>
            <li v-for="(v, i) in chain" :key="i">
              {{ v.at }} · 材料 {{ v.material_version }} / 评估 {{ v.assessment_version }} ·
              Shannon {{ v.shannon }} · {{ v.richness }} · 底栖指纹 {{ v.species_fingerprint }}（{{ v.benthos_count }} 组）
              <span class="version-reason">— {{ v.reason }}</span>
            </li>
          </ol>
        </div>
      </div>

      <h4 class="section-h">办理日志</h4>
      <ul class="event-log" data-testid="joint-event-log">
        <li v-for="(ev, i) in detail.事件日志" :key="i">
          <span class="event-time">{{ ev.时间 }}</span>
          <span class="event-action">{{ ev.动作 }}</span>
          <span class="event-actor">{{ ev.操作人 }}</span>
          <span class="event-detail">{{ ev.详情 }}</span>
        </li>
      </ul>

      <div class="detail-actions">
        <button
          class="btn primary"
          type="button"
          :data-testid="`continue-${detail.申请单号}`"
          :disabled="busy === 'continue'"
          @click="continueOriginal"
        >
          {{ busy === 'continue' ? '继续提交中…' : `继续提交原合审申请 ${detail.申请单号}（不新建申请）` }}
        </button>
        <RouterLink class="btn" :to="`/assessment_report/${detail.report_id || ''}`">打开报告详情页核对来源栏</RouterLink>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import {
  loadJointOptions,
  previewJointScope,
  createJointApplication,
  listJointApplications,
  getJointApplication,
  acceptJointStation,
  continueJointApplication,
} from '@/api/backend-service'

const route = useRoute()

const options = ref<any>({ sea_areas: [], periods: [] })
const form = reactive({
  code: 'bio_m22',
  seaArea: '',
  period: '',
  reviewer: '魏审核',
  preparer: '孔报告',
  reportId: '',
})
const scope = ref<any>(null)
const apps = ref<any[]>([])
const detail = ref<any>(null)
const currentCode = ref('')
const message = ref<{ kind: 'ok' | 'err'; text: string } | null>(null)
const busy = ref('')

const areaOptions = computed<any[]>(() => options.value.sea_areas || [])
const periodOptions = computed<string[]>(() => {
  const area = areaOptions.value.find((a) => a.sea_area === form.seaArea)
  const fromArea: string[] = area?.periods || []
  const all: string[] = options.value.periods || []
  return Array.from(new Set([...fromArea, ...all]))
})

function latestSupplement(item: any): any | null {
  const groups = item?.benthos_groups || []
  if (!groups.length) return null
  return groups[groups.length - 1]
}

function showMessage(kind: 'ok' | 'err', text: string) {
  message.value = { kind, text }
}

async function refreshOptions() {
  try {
    options.value = await loadJointOptions()
  } catch (error) {
    showMessage('err', error instanceof Error ? error.message : '合审选项读取失败')
  }
}

async function refreshApps() {
  try {
    const result = await listJointApplications()
    apps.value = result.items || []
  } catch (error) {
    showMessage('err', error instanceof Error ? error.message : '申请列表读取失败')
  }
}

function onAreaChange() {
  const area = areaOptions.value.find((a) => a.sea_area === form.seaArea)
  if (area?.periods?.length) form.period = area.periods[0]
  if (form.seaArea && form.period) void previewScope()
}

async function previewScope() {
  if (!form.seaArea || !form.period) {
    showMessage('err', '请先选择海区和监测期，再核对范围')
    return
  }
  busy.value = 'preview'
  try {
    scope.value = await previewJointScope(form.seaArea, form.period)
    showMessage('ok', `范围核对完成：${scope.value.eligible.length} 个站点进入本轮合审，排除 ${scope.value.excluded.length} 条异期记录`)
  } catch (error) {
    scope.value = null
    showMessage('err', error instanceof Error ? error.message : '范围核对失败')
  } finally {
    busy.value = ''
  }
}

async function submitApplication() {
  if (!form.seaArea || !form.period) {
    showMessage('err', '请先选择海区和监测期')
    return
  }
  busy.value = 'submit'
  message.value = null
  try {
    const payload: Record<string, unknown> = {
      code: form.code.trim() || undefined,
      sea_area: form.seaArea,
      period: form.period,
      reviewer: form.reviewer,
      preparer: form.preparer,
    }
    if (form.reportId.trim()) payload.report_id = Number(form.reportId.trim())
    const result = await createJointApplication(payload)
    if (!result.ok) {
      showMessage('err', result.message || '合审申请提交失败')
      return
    }
    showMessage('ok', result.message)
    await refreshApps()
    const code = result.application?.申请单号 || form.code.trim()
    await openDetail(code)
  } catch (error) {
    showMessage('err', error instanceof Error ? error.message : '合审申请提交失败')
  } finally {
    busy.value = ''
  }
}

async function openDetail(code: string) {
  currentCode.value = code
  try {
    const result = await getJointApplication(code)
    detail.value = result.application
  } catch (error) {
    detail.value = null
    showMessage('err', error instanceof Error ? error.message : '合审申请详情读取失败')
  }
}

async function acceptStation(station: string) {
  busy.value = `accept-${station}`
  try {
    const result = await acceptJointStation(currentCode.value, station, form.reviewer || '审核员')
    if (!result.ok) {
      showMessage('err', result.message || '分站初审受理失败')
      return
    }
    showMessage('ok', result.message)
    detail.value = result.application
    await refreshApps()
  } catch (error) {
    showMessage('err', error instanceof Error ? error.message : '分站初审受理失败')
  } finally {
    busy.value = ''
  }
}

async function continueOriginal() {
  busy.value = 'continue'
  try {
    const result = await continueJointApplication(
      currentCode.value,
      form.preparer || '孔报告',
      '南站更正提交后，编制人在报告详情页凭合审提交单继续提交已发出的原合审申请',
    )
    if (!result.ok) {
      showMessage('err', result.message || '原申请继续提交失败')
      return
    }
    showMessage('ok', result.message)
    detail.value = result.application
    await refreshApps()
  } catch (error) {
    showMessage('err', error instanceof Error ? error.message : '原申请继续提交失败')
  } finally {
    busy.value = ''
  }
}

onMounted(async () => {
  await refreshOptions()
  await refreshApps()
  if (route.query.report) form.reportId = String(route.query.report)
  if (route.query.sea_area) form.seaArea = String(route.query.sea_area)
  if (route.query.period) form.period = String(route.query.period)
  if (route.query.code) await openDetail(String(route.query.code))
})
</script>

<style scoped>
.joint-page { max-width: 1280px; }
.joint-message {
  margin: 8px 0 14px;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.6;
}
.joint-message.ok { background: #e8f8f0; border: 1px solid #9ad8b8; color: #176b45; }
.joint-message.err { background: #fde8e8; border: 1px solid #f0a8a8; color: #b42318; }
.joint-card {
  background: #fff;
  border: 1px solid var(--border, #e2e8f0);
  border-radius: 10px;
  padding: 16px 18px;
  margin-bottom: 16px;
  box-shadow: 0 1px 3px rgb(15 23 42 / 4%);
}
.card-title { margin: 0 0 12px; font-size: 16px; color: #1a5276; }
.joint-form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 12px;
}
.joint-field { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #64748b; }
.joint-field input, .joint-field select {
  padding: 8px 10px;
  border: 1px solid var(--border, #cbd5e1);
  border-radius: 6px;
  font-size: 13px;
  background: #fff;
}
.joint-form-actions { display: flex; gap: 10px; margin-top: 14px; flex-wrap: wrap; }
.scope-box { margin-top: 16px; border-top: 1px dashed #cbd5e1; padding-top: 12px; }
.scope-box h4 { margin: 0 0 10px; font-size: 14px; color: #1a5276; }
.scope-count { margin-left: 8px; font-size: 12px; color: #2980b9; font-weight: 400; }
.idx-value { font-weight: 700; color: #1a5276; }
.tag { display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 11px; white-space: nowrap; }
.tag-green { background: #e8f8f0; color: #176b45; border: 1px solid #9ad8b8; }
.tag-red { background: #fde8e8; color: #b42318; border: 1px solid #f0a8a8; }
.tag-blue { background: #e8f4fd; color: #1a5276; border: 1px solid #bdd7ee; }
.tag-gray { background: #f1f5f9; color: #64748b; border: 1px solid #dbe3ee; }
.tag.big { font-size: 13px; padding: 4px 12px; }
.excluded-box {
  margin-top: 10px;
  background: #fff7e6;
  border: 1px solid #f0c36d;
  border-radius: 8px;
  padding: 10px 14px;
  font-size: 12px;
  color: #8a5a00;
  line-height: 1.7;
}
.excluded-box ul { margin: 6px 0 0; padding-left: 18px; }
.detail-card { border-left: 4px solid #3498db; }
.detail-head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; }
.detail-sub { margin: 4px 0 0; color: #64748b; font-size: 12px; }
.meta-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 10px;
  margin: 14px 0;
  padding: 12px;
  background: #f8fafc;
  border-radius: 8px;
}
.meta-grid div { display: flex; flex-direction: column; gap: 2px; font-size: 12px; }
.meta-grid span { color: #94a3b8; }
.meta-grid strong { font-size: 13px; color: #1f2937; font-weight: 600; }
.section-h { margin: 18px 0 8px; font-size: 14px; color: #1a5276; border-left: 3px solid #3498db; padding-left: 8px; }
.diff-list { margin-top: 4px; font-size: 11px; color: #b42318; line-height: 1.5; }
.supplement-by { display: block; font-size: 11px; color: #b45309; margin-top: 2px; }
.receipt-ready { font-weight: 700; }
.sheet-accept-box {
  margin-top: 10px;
  background: #eef7ff;
  border: 1px solid #bdd7ee;
  border-radius: 8px;
  padding: 10px 14px;
  font-size: 12px;
  color: #1a5276;
  line-height: 1.7;
}
.sheet-accept-box p { margin: 6px 0 0; }
.version-chain { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 12px; }
.version-station { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px 12px; font-size: 12px; }
.version-station ol { margin: 6px 0 0; padding-left: 18px; line-height: 1.7; color: #334155; }
.version-reason { color: #94a3b8; }
.event-log { list-style: none; margin: 0; padding: 0; max-height: 240px; overflow-y: auto; border: 1px solid #e2e8f0; border-radius: 8px; }
.event-log li { display: grid; grid-template-columns: 150px 130px 80px 1fr; gap: 8px; padding: 8px 12px; border-bottom: 1px solid #f1f5f9; font-size: 12px; align-items: baseline; }
.event-log li:last-child { border-bottom: none; }
.event-time { color: #94a3b8; }
.event-action { color: #1a5276; font-weight: 700; }
.event-actor { color: #2980b9; }
.event-detail { color: #475569; line-height: 1.6; }
.detail-actions { display: flex; gap: 10px; margin-top: 18px; flex-wrap: wrap; }
@media (max-width: 900px) {
  .event-log li { grid-template-columns: 1fr; }
}
</style>
