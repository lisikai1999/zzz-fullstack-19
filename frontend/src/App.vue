<template>
  <div id="app-root">
    <nav class="sidebar">
      <div class="logo">
        <h2>库存优化</h2>
        <p class="subtitle">智能补货系统</p>
      </div>
      <ul class="nav-list">
        <li>
          <router-link to="/" class="nav-link" active-class="active">
            <span class="icon">📊</span> 库存看板
          </router-link>
        </li>
        <li>
          <router-link to="/replenishment" class="nav-link" active-class="active">
            <span class="icon">📦</span> 补货建议
          </router-link>
        </li>
        <li>
          <router-link to="/simulation" class="nav-link" active-class="active">
            <span class="icon">🔬</span> 模拟分析
          </router-link>
        </li>
      </ul>
    </nav>
    <main class="content">
      <router-view />
    </main>
  </div>
</template>

<script setup>
</script>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

:root {
  --primary: #4f46e5;
  --primary-light: #6366f1;
  --danger: #ef4444;
  --warning: #f59e0b;
  --success: #10b981;
  --bg: #f8fafc;
  --card-bg: #ffffff;
  --text: #1e293b;
  --text-muted: #64748b;
  --border: #e2e8f0;
  --sidebar-bg: #1e293b;
  --sidebar-text: #e2e8f0;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  background: var(--bg);
  color: var(--text);
}

#app-root {
  display: flex;
  min-height: 100vh;
}

.sidebar {
  width: 240px;
  background: var(--sidebar-bg);
  color: var(--sidebar-text);
  padding: 24px 0;
  position: fixed;
  height: 100vh;
  overflow-y: auto;
}

.logo {
  padding: 0 24px 24px;
  border-bottom: 1px solid rgba(255,255,255,0.1);
}

.logo h2 {
  font-size: 20px;
  font-weight: 700;
}

.subtitle {
  font-size: 12px;
  color: var(--text-muted);
  margin-top: 4px;
}

.nav-list {
  list-style: none;
  margin-top: 16px;
}

.nav-link {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 24px;
  color: var(--sidebar-text);
  text-decoration: none;
  font-size: 14px;
  transition: all 0.2s;
  border-left: 3px solid transparent;
}

.nav-link:hover {
  background: rgba(255,255,255,0.05);
}

.nav-link.active {
  background: rgba(79, 70, 229, 0.2);
  border-left-color: var(--primary-light);
  color: white;
}

.icon {
  font-size: 18px;
}

.content {
  margin-left: 240px;
  flex: 1;
  padding: 32px;
  min-width: 0;
}
</style>
