# 快消品库存优化系统

三级仓库(总仓→区域仓→门店)库存管理与智能补货系统。

## 快速启动

### 后端

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

初始化示例数据:
```bash
curl -X POST http://localhost:8000/api/seed
```

运行测试:
```bash
cd backend
pytest -v
```

### 前端

```bash
cd frontend
npm install
npm run dev
```

访问 http://localhost:3000

## 核心功能

- **库存看板**: 各仓库库存水位可视化，预警标红
- **补货建议**: 基于安全库存/ROP/EOQ的智能补货方案
- **模拟分析**: 调整服务水平参数观察成本与缺货率变化
- **需求预测**: 移动平均 + 季节性分解

## 算法说明

- **安全库存**: SS = Z × σ_d × √L
- **再订货点**: ROP = d̄ × L + SS
- **经济订货量**: EOQ = √(2DS/H)
- **牛鞭效应抑制**: 下级需求向上汇总时加指数平滑阻尼
