<template>
  <div class="replenishment">
    <header class="page-header">
      <h1>补货建议</h1>
      <p class="desc">基于需求预测、安全库存和再订货点生成的智能补货方案</p>
    </header>

    <div class="controls">
      <label class="control-label">
        服务水平:
        <select v-model="serviceLevel" @change="loadSuggestions">
          <option value="0.90">90%</option>
          <option value="0.95">95%</option>
          <option value="0.97">97%</option>
          <option value="0.99">99%</option>
        </select>
      </label>
      <label class="control-label">
        筛选:
        <select v-model="filterUrgency">
          <option value="all">全部</option>
          <option value="critical">紧急</option>
          <option value="warning">预警</option>
          <option value="normal">正常</option>
        </select>
      </label>
    </div>

    <div class="table-container">
      <table class="data-table">
        <thead>
          <tr>
            <th>紧急度</th>
            <th>仓库</th>
            <th>级别</th>
            <th>SKU</th>
            <th>当前库存</th>
            <th>安全库存</th>
            <th>再订货点</th>
            <th>EOQ</th>
            <th>日均需求</th>
            <th>建议补货量</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="s in filteredSuggestions"
            :key="`${s.warehouse_id}-${s.sku_id}`"
            :class="'row-' + s.urgency"
          >
            <td>
              <span class="urgency-dot" :class="s.urgency"></span>
              {{ urgencyLabels[s.urgency] }}
            </td>
            <td>{{ s.warehouse_name }}</td>
            <td>{{ levelLabels[s.warehouse_level] }}</td>
            <td>
              <span class="sku-code">{{ s.sku_code }}</span>
              {{ s.sku_name }}
            </td>
            <td class="num">{{ s.current_stock }}</td>
            <td class="num">{{ s.safety_stock.toFixed(0) }}</td>
            <td class="num">{{ s.reorder_point.toFixed(0) }}</td>
            <td class="num">{{ s.eoq.toFixed(0) }}</td>
            <td class="num">{{ s.avg_daily_demand.toFixed(1) }}</td>
            <td class="num highlight">
              <strong v-if="s.suggested_order_qty > 0">{{ s.suggested_order_qty.toFixed(0) }}</strong>
              <span v-else class="no-action">—</span>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import axios from 'axios'

const suggestions = ref([])
const serviceLevel = ref('0.95')
const filterUrgency = ref('all')

const levelLabels = { central: '总仓', regional: '区域仓', store: '门店' }
const urgencyLabels = { critical: '紧急', warning: '预警', normal: '正常' }

const filteredSuggestions = computed(() => {
  if (filterUrgency.value === 'all') return suggestions.value
  return suggestions.value.filter(s => s.urgency === filterUrgency.value)
})

async function loadSuggestions() {
  try {
    const resp = await axios.get(`/api/replenishment?service_level=${serviceLevel.value}`)
    suggestions.value = resp.data
  } catch (e) {
    console.error('Failed to load suggestions:', e)
  }
}

onMounted(loadSuggestions)
</script>

<style scoped>
.page-header { margin-bottom: 20px; }
.page-header h1 { font-size: 24px; font-weight: 700; }
.desc { color: var(--text-muted); font-size: 14px; margin-top: 4px; }

.controls {
  display: flex;
  gap: 20px;
  margin-bottom: 20px;
}
.control-label {
  font-size: 14px;
  font-weight: 500;
  display: flex;
  align-items: center;
  gap: 8px;
}
.control-label select {
  padding: 6px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  font-size: 14px;
  background: white;
}

.table-container {
  background: var(--card-bg);
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
  border: 1px solid var(--border);
}
.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.data-table th {
  background: #f1f5f9;
  padding: 12px 14px;
  text-align: left;
  font-weight: 600;
  color: var(--text-muted);
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}
.data-table td {
  padding: 10px 14px;
  border-top: 1px solid var(--border);
}
.data-table .num { text-align: right; font-variant-numeric: tabular-nums; }
.data-table .highlight { color: var(--primary); }

.row-critical { background: #fef2f2; }
.row-warning { background: #fffbeb; }

.urgency-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  margin-right: 6px;
}
.urgency-dot.critical { background: var(--danger); }
.urgency-dot.warning { background: var(--warning); }
.urgency-dot.normal { background: var(--success); }

.sku-code {
  color: var(--text-muted);
  font-size: 11px;
  margin-right: 4px;
}
.no-action { color: var(--text-muted); }
</style>
