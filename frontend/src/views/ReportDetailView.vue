<template>
  <section class="page report-detail-page" data-testid="report-detail-page">
    <header class="page-head">
      <div>
        <RouterLink class="back-link" to="/assessment_report">← 返回评价报告列表</RouterLink>
        <h2>报告详情：{{ detail?.report?.报告标题 || '加载中…' }}</h2>
        <p class="page-desc">
          编制人从本页领取/核对合审提交单；南站更正提交后，重新打开本页即可从下方找到已发出的原合审申请继续提交。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/joint-review">打开多站合审工作台</RouterLink>
        <RouterLink class="btn" to="/biodiversity_index">去生物多样性评估更正指数</RouterLink>
      </div>
    </header>

    <div v-if="loading" class="joint-card">报告详情加载中…</div>
    <div v-else-if="error" class="joint-message err" data-testid="report-detail-error">{{ error }}</div>
    <template v-else-if="detail">
      <!-- 报告档案 -->
      <div class="joint-card" data-testid="report-archive">
        <h3 class="card-title">报告档案</h3>
        <div class="meta-grid">
          <div><span>报告 id</span><strong>#{{ detail.report.id }}</strong></div>
          <div><span>报告状态</span><strong><span class="tag tag-blue">{{ detail.report.status }}</span></strong></div>
          <div><span>监测周期</span><strong>{{ detail.report.监测周期 }}</strong></div>
          <div><span>评价海域</span><strong>{{ detail.report.评价海域 }}</strong></div>
          <div><span>环境等级</span><strong>{{ detail.report.环境等级 }}</strong></div>
          <div><span>编制人</span><strong>{{ detail.report.编制人 }}</strong></div>
          <div><span>报告状态字段</span><strong>{{ detail.report.报告状态 }}</strong></div>
          <div><span>合审申请单号</span><strong>{{ detail.report.合审申请单号 || '尚未关联' }}</strong></div>
          <div class="meta-wide"><span>主要结论</span><strong>{{ detail.report.主要结论 }}</strong></div>
          <div class="meta-wide"><span>备注说明</span><strong>{{ detail.report.备注说明 }}</strong></div>
        </div>
      </div>

      <!-- 来源栏：每个站点一行，按原合审单去重 -->
      <div class="joint-card" data-testid="report-sources-card">
        <h3 class="card-title">
          报告来源栏
          <span class="title-hint">（按合审申请单号 + 站点去重；重提原请求不会出现两份北站）</span>
        </h3>
        <table class="data-table" data-testid="report-sources">
          <thead>
            <tr>
              <th>来源站点</th><th>来源合审申请</th><th>合审提交单</th><th>监测周期</th>
              <th>本轮 Shannon</th><th>评估版本</th><th>物种丰富度</th><th>受理方式</th><th>回执号 / 状态</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="src in detail.sources" :key="`${src.申请单号}-${src.站点}`" :data-testid="`source-row-${src.站点}`">
              <td><strong>{{ src.站点 }}</strong></td>
              <td>{{ src.申请单号 }}</td>
              <td>{{ src.合审单号 }}</td>
              <td>{{ src.监测周期 }}</td>
              <td class="idx-value" :data-testid="`source-shannon-${src.站点}`">{{ src.Shannon指数 }}</td>
              <td>{{ src.评估版本 }}</td>
              <td>{{ src.物种丰富度 }}</td>
              <td>{{ src.受理方式 }}</td>
              <td>
                <span v-if="src.回执号" class="tag tag-green">{{ src.回执号 }} · {{ src.回执状态 }}</span>
                <span v-else class="tag tag-gray">待初审</span>
              </td>
            </tr>
            <tr v-if="!detail.sources.length">
              <td colspan="9" class="empty-state">
                来源栏暂无合审来源。请在下方合审提交单卡片发起多站合审（整单一次提交，无需勾选站点）。
              </td>
            </tr>
          </tbody>
        </table>
        <div v-if="Object.keys(detail.source_duplicates || {}).length" class="dup-alert" data-testid="source-duplicate-alert">
          来源重复：{{ JSON.stringify(detail.source_duplicates) }}
        </div>
        <div v-else class="source-ok" data-testid="source-unique-ok">
          来源核对通过：{{ detail.sources.length }} 个站点各一行，无重复站点来源
        </div>
      </div>

      <!-- 合审提交单 + 原申请继续提交 -->
      <div class="joint-card" data-testid="joint-sheet-card">
        <h3 class="card-title">合审提交单与已发出的原合审申请</h3>
        <div v-if="message" class="joint-message" :class="message.kind" data-testid="report-page-message">{{ message.text }}</div>

        <div v-for="app in detail.applications" :key="app.申请单号" class="sheet-block" :data-testid="`sheet-block-${app.申请单号}`">
          <div class="sheet-head">
            <div>
              <strong class="sheet-code" data-testid="sheet-code">{{ app.提交单?.提交单号 }}</strong>
              <span class="tag tag-blue">{{ app.状态 }}</span>
              <span class="sheet-app-code">原合审申请：{{ app.申请单号 }}</span>
            </div>
            <RouterLink class="link" :to="`/joint-review?code=${encodeURIComponent(app.申请单号)}`">在合审工作台打开</RouterLink>
          </div>
          <dl class="sheet-meta">
            <dt>海区 / 监测期</dt><dd>{{ app.海域 }} · {{ app.监测周期 }}</dd>
            <dt>审核员 / 编制人</dt><dd>{{ app.审核员 }} / {{ app.编制人 }}</dd>
            <dt>单内站点范围</dt><dd>{{ (app.范围 || []).map((i: any) => `${i.station}(${i.shannon},${i.assessment_version})`).join('、') }}</dd>
            <dt>异期排除</dt><dd>{{ (app.排除记录 || []).length }} 条（{{ (app.排除记录 || []).map((e: any) => `${e.station}${e.period_label}Shannon${e.shannon}`).join('；') || '无' }}）</dd>
          </dl>

          <h4 class="section-h">本次实际进入初审的范围（编制人用提交单核对）</h4>
          <table class="data-table" data-testid="report-sheet-scope">
            <thead>
              <tr><th>站点</th><th>本轮 Shannon</th><th>版本</th><th>受理方式</th><th>回执号</th><th>状态</th></tr>
            </thead>
            <tbody>
              <tr v-for="row in app.提交单?.实际进入初审范围 || []" :key="row.站点" :data-testid="`report-scope-${row.站点}`">
                <td><strong>{{ row.站点 }}</strong></td>
                <td class="idx-value">{{ row.Shannon指数 }}</td>
                <td>{{ row.评估版本 }}</td>
                <td>{{ row.受理方式 }}</td>
                <td>{{ row.回执号 || '—' }}</td>
                <td><span :class="['tag', row.回执状态 === '可继续审' ? 'tag-green' : 'tag-gray']">{{ row.回执状态 || '待受理' }}</span></td>
              </tr>
              <tr v-if="!(app.提交单?.实际进入初审范围 || []).length">
                <td colspan="6" class="empty-state">原申请已发出，尚未受理初审；可在合审工作台为材料一致的站点先出分站回执。</td>
              </tr>
            </tbody>
          </table>

          <div class="receipt-strip" data-testid="report-receipts">
            <article v-for="r in app.回执" :key="r.回执号" class="receipt-card" :class="{ ready: r.状态 === '可继续审' }" :data-testid="`report-receipt-${r.站点}`">
              <strong>{{ r.站点 }}回执</strong>
              <span class="receipt-no">{{ r.回执号 }}</span>
              <span>{{ r.受理方式 }} · {{ r.受理范围 }}</span>
              <span>本轮 Shannon {{ r.Shannon指数 }}（{{ r.评估版本 }}）</span>
              <span class="tag tag-green">{{ r.状态 }}</span>
            </article>
            <span v-if="!app.回执.length" class="muted">暂无回执</span>
          </div>

          <div class="sheet-actions">
            <button
              class="btn primary"
              type="button"
              :data-testid="`continue-original-${app.申请单号}`"
              :disabled="busyCode === app.申请单号"
              @click="continueOriginal(app.申请单号)"
            >
              {{ busyCode === app.申请单号 ? '继续提交中…' : `继续提交原合审申请 ${app.申请单号}（不新建申请）` }}
            </button>
            <RouterLink class="btn" :to="`/biodiversity_index`">如需更正南站指数，先去生物多样性评估</RouterLink>
          </div>
        </div>

        <div v-if="!detail.applications.length" class="no-sheet" data-testid="no-sheet">
          <p>本报告还没有合审提交单。</p>
          <RouterLink class="btn primary" :to="`/joint-review?report=${detail.report.id}`">
            从多站合审入口发起（携带本报告 #{{ detail.report.id }}）
          </RouterLink>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { getReportJointDetail, continueJointApplication } from '@/api/backend-service'

const props = defineProps<{ id: string }>()

const detail = ref<any>(null)
const loading = ref(true)
const error = ref('')
const message = ref<{ kind: 'ok' | 'err'; text: string } | null>(null)
const busyCode = ref('')

async function load() {
  loading.value = true
  error.value = ''
  try {
    detail.value = await getReportJointDetail(props.id)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '报告详情读取失败'
  } finally {
    loading.value = false
  }
}

async function continueOriginal(code: string) {
  busyCode.value = code
  message.value = null
  try {
    const result = await continueJointApplication(
      code,
      detail.value?.report?.编制人 || '孔报告',
      '南站更正已提交；重新打开报告详情页，从本页找到已发出的原合审申请继续提交',
    )
    if (!result.ok) {
      message.value = { kind: 'err', text: result.message || '继续提交失败' }
      return
    }
    message.value = { kind: 'ok', text: result.message }
    await load()
  } catch (e) {
    message.value = { kind: 'err', text: e instanceof Error ? e.message : '继续提交失败' }
  } finally {
    busyCode.value = ''
  }
}

onMounted(load)
</script>

<style scoped>
.report-detail-page { max-width: 1280px; }
.back-link { display: inline-block; margin-bottom: 6px; font-size: 13px; }
.joint-card {
  background: #fff;
  border: 1px solid var(--border, #e2e8f0);
  border-radius: 10px;
  padding: 16px 18px;
  margin-bottom: 16px;
  box-shadow: 0 1px 3px rgb(15 23 42 / 4%);
}
.card-title { margin: 0 0 12px; font-size: 16px; color: #1a5276; }
.title-hint { font-size: 12px; color: #94a3b8; font-weight: 400; }
.joint-message { margin-bottom: 12px; padding: 10px 14px; border-radius: 8px; font-size: 13px; line-height: 1.6; }
.joint-message.ok { background: #e8f8f0; border: 1px solid #9ad8b8; color: #176b45; }
.joint-message.err { background: #fde8e8; border: 1px solid #f0a8a8; color: #b42318; }
.meta-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 10px; }
.meta-grid div { display: flex; flex-direction: column; gap: 2px; font-size: 12px; background: #f8fafc; border-radius: 8px; padding: 8px 10px; }
.meta-grid span { color: #94a3b8; }
.meta-grid strong { font-size: 13px; color: #1f2937; font-weight: 600; }
.meta-wide { grid-column: 1 / -1; }
.idx-value { font-weight: 700; color: #1a5276; }
.tag { display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 11px; white-space: nowrap; }
.tag-green { background: #e8f8f0; color: #176b45; border: 1px solid #9ad8b8; }
.tag-blue { background: #e8f4fd; color: #1a5276; border: 1px solid #bdd7ee; }
.tag-gray { background: #f1f5f9; color: #64748b; border: 1px solid #dbe3ee; }
.source-ok { margin-top: 10px; font-size: 12px; color: #176b45; background: #e8f8f0; border: 1px solid #9ad8b8; border-radius: 6px; padding: 8px 12px; }
.dup-alert { margin-top: 10px; font-size: 12px; color: #b42318; background: #fde8e8; border: 1px solid #f0a8a8; border-radius: 6px; padding: 8px 12px; }
.sheet-block { border: 1px solid #bdd7ee; border-radius: 10px; padding: 14px; margin-top: 12px; background: linear-gradient(135deg, #f4faff 0%, #ffffff 60%); }
.sheet-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.sheet-code { font-size: 16px; color: #1a5276; margin-right: 10px; }
.sheet-app-code { margin-left: 10px; font-size: 13px; color: #475569; }
.sheet-meta { display: grid; grid-template-columns: 150px 1fr; gap: 6px 12px; margin: 12px 0; font-size: 13px; }
.sheet-meta dt { color: #94a3b8; }
.sheet-meta dd { margin: 0; color: #1f2937; line-height: 1.6; }
.section-h { margin: 16px 0 8px; font-size: 14px; color: #1a5276; border-left: 3px solid #3498db; padding-left: 8px; }
.receipt-strip { display: flex; gap: 10px; flex-wrap: wrap; margin: 12px 0; }
.receipt-card {
  display: flex; flex-direction: column; gap: 3px;
  min-width: 220px; flex: 1;
  background: #fff; border: 1px solid #dbe3ee; border-left: 4px solid #94a3b8;
  border-radius: 8px; padding: 10px 12px; font-size: 12px; color: #475569;
}
.receipt-card.ready { border-left-color: #27ae60; background: #f6fdf9; }
.receipt-no { font-family: monospace; color: #1a5276; font-weight: 700; }
.sheet-actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 12px; }
.no-sheet { text-align: center; padding: 24px 0; color: #64748b; }
.no-sheet .btn { margin-top: 10px; }
.muted { color: #94a3b8; font-size: 12px; }
</style>
