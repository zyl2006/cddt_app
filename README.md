# cddt_app

成都地铁实时列车数据本地代理与可视化页面（含仿官网查询页 & 3D 实时监控大屏）。

## 文件说明

- `server.py`：零依赖本地代理服务器（Python 3 标准库）
- `code_artifact.html`：仿官网实时查询页（列车状态与断面客流）
- `3d_mini_chengdu_3d.html`：全线网 3D 实时运行监控大屏

## 快速开始

```bash
python3 server.py
```

默认监听 `http://127.0.0.1:8787`，可通过参数自定义：

```bash
python3 server.py --host 127.0.0.1 --port 8787
```

启动后可直接访问：

- 首页（自动打开 `code_artifact.html`）：http://127.0.0.1:8787/
- 实时查询页：http://127.0.0.1:8787/code_artifact.html
- 3D 实时监控大屏：http://127.0.0.1:8787/3d_mini_chengdu_3d.html

## 代理接口

| 路径 | 说明 |
| :--- | :--- |
| `/op/*` | 反向代理至 `https://app.cdmetro.chengdurail.cn/op/*` |
| `/amap-subway` | 反向代理并内存缓存（1 小时）高德成都地铁坐标 JSON |

服务在返回本地 `.html` 时会自动把 `https://app.cdmetro.chengdurail.cn` 替换为同源空路径 `""`，避免浏览器跨域限制。
