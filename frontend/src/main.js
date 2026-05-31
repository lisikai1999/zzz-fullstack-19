import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import Dashboard from './views/Dashboard.vue'
import Replenishment from './views/Replenishment.vue'
import Simulation from './views/Simulation.vue'

const routes = [
  { path: '/', name: 'Dashboard', component: Dashboard },
  { path: '/replenishment', name: 'Replenishment', component: Replenishment },
  { path: '/simulation', name: 'Simulation', component: Simulation },
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

const app = createApp(App)
app.use(router)
app.mount('#app')
