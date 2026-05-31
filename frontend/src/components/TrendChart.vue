<template>
  <div class="trend-chart-wrapper">
    <h4>{{ title }}</h4>
    <canvas ref="canvas"></canvas>
  </div>
</template>

<script setup>
import { ref, onMounted, watch } from 'vue'
import { Chart, registerables } from 'chart.js'

Chart.register(...registerables)

const props = defineProps({
  title: { type: String, default: '需求趋势' },
  labels: { type: Array, default: () => [] },
  historical: { type: Array, default: () => [] },
  forecast: { type: Array, default: () => [] }
})

const canvas = ref(null)
let chartInstance = null

function render() {
  if (!canvas.value) return
  if (chartInstance) chartInstance.destroy()

  const allLabels = [
    ...props.labels.slice(0, props.historical.length),
    ...Array.from({ length: props.forecast.length }, (_, i) => `预测+${i + 1}`)
  ]

  chartInstance = new Chart(canvas.value, {
    type: 'line',
    data: {
      labels: allLabels,
      datasets: [
        {
          label: '历史出库',
          data: [...props.historical, ...Array(props.forecast.length).fill(null)],
          borderColor: '#4f46e5',
          backgroundColor: 'rgba(79, 70, 229, 0.05)',
          fill: true,
          tension: 0.3,
          pointRadius: 1
        },
        {
          label: '预测需求',
          data: [...Array(props.historical.length).fill(null), ...props.forecast],
          borderColor: '#f59e0b',
          borderDash: [5, 5],
          backgroundColor: 'rgba(245, 158, 11, 0.05)',
          fill: true,
          tension: 0.3,
          pointRadius: 2
        }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: 'top', labels: { boxWidth: 12 } } },
      scales: {
        x: { grid: { display: false } },
        y: { beginAtZero: true, title: { display: true, text: '数量' } }
      }
    }
  })
}

onMounted(render)
watch(() => [props.historical, props.forecast], render, { deep: true })
</script>

<style scoped>
.trend-chart-wrapper {
  background: var(--card-bg);
  border-radius: 12px;
  padding: 20px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
  border: 1px solid var(--border);
  height: 300px;
}
.trend-chart-wrapper h4 {
  font-size: 14px;
  font-weight: 600;
  margin-bottom: 12px;
}
canvas {
  max-height: 240px;
}
</style>
