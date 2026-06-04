<template>
  <div class="simulation">
    <header class="page-header">
      <h1>模拟分析</h1>
      <p class="desc">调整服务水平和需求参数，观察对库存成本与缺货率的影响</p>
    </header>

    <div class="sim-layout">
      <aside class="params-panel">
        <h3>模拟参数</h3>
        <div class="param-group">
          <label>服务水平 ({{ (params.service_level * 100).toFixed(0) }}%)</label>
          <input
            type="range"
            v-model.number="params.service_level"
            min="0.80"
            max="0.999"
            step="0.01"
          />
          <div class="range-labels">
            <span>80%</span><span>99.9%</span>
          </div>
        </div>
        <div class="param-group">
          <label>需求倍率 ({{ params.demand_multiplier.toFixed(1) }}x)</label>
          <input
            type="range"
            v-model.number="params.demand_multiplier"
            min="0.5"
            max="2.0"
            step="0.1"
          />
          <div class="range-labels">
            <span>0.5x</span><span>2.0x</span>
          </div>
        </div>
        <div class="param-group">
          <label>提前期覆盖 (天)</label>
          <input
            type="number"
            v-model.number="params.lead_time_override"
            min="1"
            max="30"
            placeholder="使用默认值"
          />
        </div>
        <div class="param-group">
          <label>仿真次数 ({{ params.n_simulations }})</label>
          <input
            type="range"
            v-model.number="params.n_simulations"
            min="50"
            max="1000"
            step="50"
          />
          <div class="range-labels">
            <span>50</span><span>1000</span>
          </div>
        </div>
        <div class="param-group">
          <label>随机种子</label>
          <input
            type="number"
            v-model.number="params.random_seed"
            min="0"
            max="999999"
            placeholder="留空使用真随机"
          />
          <div class="param-hint">设置固定值可复现结果</div>
        </div>
        <button class="run-btn" @click="runSimulation" :disabled="loading">
          {{ loading ? '计算中...' : '运行模拟' }}
        </button>
      </aside>

      <div class="results-area">
        <div v-if="result" class="results-content">
          <div class="kpi-cards">
            <div class="kpi-card">
              <span class="kpi-label">总持有成本</span>
              <span class="kpi-value">¥{{ result.total_holding_cost.toLocaleString() }}</span>
            </div>
            <div class="kpi-card">
              <span class="kpi-label">平均缺货率</span>
              <span class="kpi-value" :class="{ danger: result.avg_stockout_rate > 0.05 }">
                {{ (result.avg_stockout_rate * 100).toFixed(2) }}%
              </span>
            </div>
            <div class="kpi-card">
              <span class="kpi-label">安全库存总值</span>
              <span class="kpi-value">¥{{ result.total_safety_stock_value.toLocaleString() }}</span>
            </div>
          </div>

          <div class="chart-section">
            <h3>服务水平 vs 库存成本趋势</h3>
            <div class="chart-container">
              <canvas ref="chartCanvas"></canvas>
            </div>
          </div>

          <div class="sim-table-container">
            <h3>模拟补货建议</h3>
            <table class="sim-table">
              <thead>
                <tr>
                  <th>仓库</th>
                  <th>SKU</th>
                  <th>安全库存</th>
                  <th>再订货点</th>
                  <th>建议补货量</th>
                  <th>紧急度</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="s in result.suggestions.slice(0, 20)" :key="`${s.warehouse_id}-${s.sku_id}`">
                  <td>{{ s.warehouse_name }}</td>
                  <td>{{ s.sku_code }} {{ s.sku_name }}</td>
                  <td class="num">{{ s.safety_stock.toFixed(0) }}</td>
                  <td class="num">{{ s.reorder_point.toFixed(0) }}</td>
                  <td class="num">{{ s.suggested_order_qty.toFixed(0) }}</td>
                  <td>
                    <span class="urgency-badge" :class="s.urgency">{{ urgencyLabels[s.urgency] }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div v-else class="empty-state">
          <p>调整左侧参数后点击"运行模拟"查看结果</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, nextTick } from 'vue'
import axios from 'axios'
import { Chart, registerables } from 'chart.js'

Chart.register(...registerables)

const urgencyLabels = { critical: '紧急', warning: '预警', normal: '正常' }

const params = ref({
  service_level: 0.95,
  demand_multiplier: 1.0,
  lead_time_override: null,
  n_simulations: 200,
  random_seed: null
})

const result = ref(null)
const loading = ref(false)
const chartCanvas = ref(null)
let chartInstance = null

const trendData = ref([])

async function runSimulation() {
  loading.value = true
  try {
    const payload = { ...params.value }
    if (!payload.lead_time_override) {
      delete payload.lead_time_override
    }
    if (payload.random_seed === null || payload.random_seed === '') {
      delete payload.random_seed
    }
    const resp = await axios.post('/api/simulate', payload)
    result.value = resp.data

    trendData.value.push({
      serviceLevel: params.value.service_level,
      holdingCost: resp.data.total_holding_cost,
      stockoutRate: resp.data.avg_stockout_rate
    })
    trendData.value.sort((a, b) => a.serviceLevel - b.serviceLevel)

    await nextTick()
    renderChart()
  } catch (e) {
    console.error('Simulation failed:', e)
  } finally {
    loading.value = false
  }
}

function renderChart() {
  if (!chartCanvas.value) return
  if (chartInstance) chartInstance.destroy()

  const labels = trendData.value.map(d => (d.serviceLevel * 100).toFixed(0) + '%')
  chartInstance = new Chart(chartCanvas.value, {
    type: 'line',
    data: {
      labels,
      datasets: [
        {
          label: '持有成本 (¥)',
          data: trendData.value.map(d => d.holdingCost),
          borderColor: '#4f46e5',
          backgroundColor: 'rgba(79, 70, 229, 0.1)',
          fill: true,
          yAxisID: 'y',
          tension: 0.3
        },
        {
          label: '缺货率 (%)',
          data: trendData.value.map(d => d.stockoutRate * 100),
          borderColor: '#ef4444',
          backgroundColor: 'rgba(239, 68, 68, 0.1)',
          fill: true,
          yAxisID: 'y1',
          tension: 0.3
        }
      ]
    },
    options: {
      responsive: true,
      interaction: { intersect: false, mode: 'index' },
      plugins: { legend: { position: 'top' } },
      scales: {
        y: { type: 'linear', position: 'left', title: { display: true, text: '持有成本 (¥)' } },
        y1: { type: 'linear', position: 'right', title: { display: true, text: '缺货率 (%)' }, grid: { drawOnChartArea: false } }
      }
    }
  })
}
</script>

<style scoped>
.page-header { margin-bottom: 24px; }
.page-header h1 { font-size: 24px; font-weight: 700; }
.desc { color: var(--text-muted); font-size: 14px; margin-top: 4px; }

.sim-layout {
  display: grid;
  grid-template-columns: 280px 1fr;
  gap: 24px;
}

.params-panel {
  background: var(--card-bg);
  border-radius: 12px;
  padding: 20px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
  border: 1px solid var(--border);
  height: fit-content;
  position: sticky;
  top: 20px;
}
.params-panel h3 {
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 20px;
}

.param-group {
  margin-bottom: 20px;
}
.param-group label {
  display: block;
  font-size: 13px;
  font-weight: 500;
  margin-bottom: 6px;
  color: var(--text);
}
.param-group input[type="range"] {
  width: 100%;
  accent-color: var(--primary);
}
.param-group input[type="number"] {
  width: 100%;
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  font-size: 14px;
}
.range-labels {
  display: flex;
  justify-content: space-between;
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}
.param-hint {
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 4px;
}

.run-btn {
  width: 100%;
  padding: 12px;
  background: var(--primary);
  color: white;
  border: none;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s;
}
.run-btn:hover { background: var(--primary-light); }
.run-btn:disabled { opacity: 0.6; cursor: not-allowed; }

.results-area {
  min-width: 0;
}

.kpi-cards {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-bottom: 24px;
}
.kpi-card {
  background: var(--card-bg);
  border-radius: 10px;
  padding: 20px;
  text-align: center;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
  border: 1px solid var(--border);
}
.kpi-label {
  display: block;
  font-size: 12px;
  color: var(--text-muted);
  margin-bottom: 6px;
}
.kpi-value {
  display: block;
  font-size: 22px;
  font-weight: 700;
  color: var(--text);
}
.kpi-value.danger { color: var(--danger); }

.chart-section {
  background: var(--card-bg);
  border-radius: 12px;
  padding: 20px;
  margin-bottom: 24px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
  border: 1px solid var(--border);
}
.chart-section h3 {
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 16px;
}
.chart-container {
  height: 300px;
  position: relative;
}

.sim-table-container {
  background: var(--card-bg);
  border-radius: 12px;
  padding: 20px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
  border: 1px solid var(--border);
}
.sim-table-container h3 {
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 12px;
}
.sim-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.sim-table th {
  background: #f1f5f9;
  padding: 10px 12px;
  text-align: left;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-muted);
}
.sim-table td {
  padding: 8px 12px;
  border-top: 1px solid var(--border);
}
.sim-table .num { text-align: right; }

.urgency-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 600;
}
.urgency-badge.critical { background: #fee2e2; color: var(--danger); }
.urgency-badge.warning { background: #fef3c7; color: #b45309; }
.urgency-badge.normal { background: #d1fae5; color: #065f46; }

.empty-state {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: 400px;
  color: var(--text-muted);
  font-size: 15px;
}
</style>
