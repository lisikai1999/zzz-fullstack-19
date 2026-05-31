<template>
  <div class="dashboard">
    <header class="page-header">
      <h1>库存看板</h1>
      <p class="desc">实时监控各仓库库存水位，红色预警需要立即补货</p>
    </header>

    <div class="stats-bar">
      <div class="stat-card">
        <span class="stat-value">{{ totalItems }}</span>
        <span class="stat-label">监控SKU数</span>
      </div>
      <div class="stat-card danger">
        <span class="stat-value">{{ criticalCount }}</span>
        <span class="stat-label">紧急缺货</span>
      </div>
      <div class="stat-card warning">
        <span class="stat-value">{{ warningCount }}</span>
        <span class="stat-label">库存预警</span>
      </div>
      <div class="stat-card success">
        <span class="stat-value">{{ normalCount }}</span>
        <span class="stat-label">正常库存</span>
      </div>
    </div>

    <div class="warehouse-groups">
      <div v-for="group in warehouseGroups" :key="group.level" class="warehouse-group">
        <h3 class="group-title">
          {{ levelLabels[group.level] }}
          <span class="badge">{{ group.items.length }}</span>
        </h3>
        <div class="cards-grid">
          <div
            v-for="item in group.items"
            :key="`${item.warehouse_id}-${item.sku_id}`"
            class="inventory-card"
            :class="item.status"
          >
            <div class="card-header">
              <span class="wh-name">{{ item.warehouse_name }}</span>
              <span class="status-badge" :class="item.status">
                {{ statusLabels[item.status] }}
              </span>
            </div>
            <div class="card-body">
              <div class="sku-info">
                <span class="sku-code">{{ item.sku_code }}</span>
                <span class="sku-name">{{ item.sku_name }}</span>
              </div>
              <div class="water-level">
                <div class="level-bar">
                  <div
                    class="level-fill"
                    :class="item.status"
                    :style="{ width: Math.min(item.utilization * 100, 100) + '%' }"
                  ></div>
                  <div
                    class="rop-marker"
                    :style="{ left: Math.min((item.reorder_point / item.max_capacity) * 100, 100) + '%' }"
                  ></div>
                </div>
                <div class="level-text">
                  <span>{{ item.current_stock }} / {{ item.max_capacity }}</span>
                  <span class="pct">{{ (item.utilization * 100).toFixed(1) }}%</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="trend-section" v-if="forecastData">
      <h3 class="section-title">需求预测趋势</h3>
      <TrendChart
        title="示例SKU出库趋势与预测"
        :labels="forecastData.historical.map((_, i) => `D-${forecastData.historical.length - i}`)"
        :historical="forecastData.historical"
        :forecast="forecastData.forecast"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import axios from 'axios'
import TrendChart from '../components/TrendChart.vue'

const items = ref([])
const forecastData = ref(null)
const levelLabels = { central: '总仓', regional: '区域仓', store: '门店' }
const statusLabels = { critical: '紧急', warning: '预警', normal: '正常' }

const totalItems = computed(() => items.value.length)
const criticalCount = computed(() => items.value.filter(i => i.status === 'critical').length)
const warningCount = computed(() => items.value.filter(i => i.status === 'warning').length)
const normalCount = computed(() => items.value.filter(i => i.status === 'normal').length)

const warehouseGroups = computed(() => {
  const groups = {}
  for (const item of items.value) {
    if (!groups[item.warehouse_level]) {
      groups[item.warehouse_level] = { level: item.warehouse_level, items: [] }
    }
    groups[item.warehouse_level].items.push(item)
  }
  const order = ['central', 'regional', 'store']
  return order.filter(l => groups[l]).map(l => groups[l])
})

onMounted(async () => {
  try {
    const resp = await axios.get('/api/dashboard')
    items.value = resp.data
    if (items.value.length > 0) {
      const first = items.value[0]
      const fResp = await axios.get(`/api/forecast/${first.warehouse_id}/${first.sku_id}?horizon=14`)
      forecastData.value = fResp.data
    }
  } catch (e) {
    console.error('Failed to load dashboard:', e)
  }
})
</script>

<style scoped>
.page-header {
  margin-bottom: 24px;
}
.page-header h1 {
  font-size: 24px;
  font-weight: 700;
}
.desc {
  color: var(--text-muted);
  font-size: 14px;
  margin-top: 4px;
}

.stats-bar {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  margin-bottom: 32px;
}
.stat-card {
  background: var(--card-bg);
  border-radius: 12px;
  padding: 20px;
  text-align: center;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
  border: 1px solid var(--border);
}
.stat-card.danger { border-left: 4px solid var(--danger); }
.stat-card.warning { border-left: 4px solid var(--warning); }
.stat-card.success { border-left: 4px solid var(--success); }
.stat-value {
  display: block;
  font-size: 28px;
  font-weight: 700;
}
.stat-card.danger .stat-value { color: var(--danger); }
.stat-card.warning .stat-value { color: var(--warning); }
.stat-card.success .stat-value { color: var(--success); }
.stat-label {
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 4px;
}

.warehouse-group {
  margin-bottom: 28px;
}
.group-title {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 12px;
  display: flex;
  align-items: center;
  gap: 8px;
}
.badge {
  background: var(--primary);
  color: white;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
}

.cards-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 12px;
}

.inventory-card {
  background: var(--card-bg);
  border-radius: 10px;
  padding: 16px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
  border: 1px solid var(--border);
  transition: transform 0.15s, box-shadow 0.15s;
}
.inventory-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(0,0,0,0.1);
}
.inventory-card.critical {
  border-left: 4px solid var(--danger);
  background: #fef2f2;
}
.inventory-card.warning {
  border-left: 4px solid var(--warning);
  background: #fffbeb;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}
.wh-name {
  font-weight: 600;
  font-size: 13px;
}
.status-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 4px;
  font-weight: 600;
}
.status-badge.critical { background: var(--danger); color: white; }
.status-badge.warning { background: var(--warning); color: white; }
.status-badge.normal { background: var(--success); color: white; }

.sku-info {
  margin-bottom: 10px;
}
.sku-code {
  font-size: 12px;
  color: var(--text-muted);
  margin-right: 8px;
}
.sku-name {
  font-size: 14px;
  font-weight: 500;
}

.water-level {
  margin-top: 8px;
}
.level-bar {
  position: relative;
  height: 8px;
  background: #e2e8f0;
  border-radius: 4px;
  overflow: visible;
}
.level-fill {
  height: 100%;
  border-radius: 4px;
  transition: width 0.5s ease;
}
.level-fill.normal { background: linear-gradient(90deg, var(--success), #34d399); }
.level-fill.warning { background: linear-gradient(90deg, var(--warning), #fbbf24); }
.level-fill.critical { background: linear-gradient(90deg, var(--danger), #f87171); }

.rop-marker {
  position: absolute;
  top: -3px;
  width: 2px;
  height: 14px;
  background: var(--primary);
  border-radius: 1px;
}

.level-text {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 4px;
}
.pct {
  font-weight: 600;
}

.trend-section {
  margin-top: 32px;
}
.section-title {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 12px;
}
</style>
