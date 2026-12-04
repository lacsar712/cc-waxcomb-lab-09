# 养蜂巢脾蜜检台 · cc-waxcomb-lab

蜂场摇蜜灌装抽检合规台（养蜂巢脾蜜检垂类）。

- 端口：**13600**
- 栈：Pyramid + Waitress；多 HTML 真翻页 + 底栏琥珀蜂蜡风
- 主链：蜂群册 → 采蜜班次 → 巢脾抽检 → 摇蜜落桶 → 水分折射 → 掺假筛查 → 灌装批 → 标签封存
- 登录：`dispatcher` / `waxcomb`（最高权限，登录页已预填）；`observer` / `waxcomb`（只读）

## 退蜜色谱禁封标签（waxcomb-09）

- 掺假筛查判 `退蜜` 的色谱裁片（如 `SH-勐腊-04` / `AD-04`）进退蜜集合，标签激光台只读**非退蜜裁片集合**，退蜜批压封一律 400 见红，`label_seal` 封存行零增。
- 压封签前先读 `GET /api/gate/seal-decision?shift_no=`，三类拒因分灯不混：
  `reject_adulteration`（退蜜色谱）/ `screen_uncleared`（未清可疑）/ `refract_blank`（折射空白）。
- 封存只走单轨写口 `POST /api/labels/{id}/seal`：`BEGIN IMMEDIATE` 取写锁 + 条件 `UPDATE ... WHERE status!='已封存'`，同窗两化验员并发只准一路成功，封存审计印不叠双；旧 `/status` 口封存动作收编同一闸门。
- 退蜜裁片集合：`GET /api/adulterations/rejected`；色谱按班次读档（退蜜读退蜜档）：`GET /api/adulterations/by-shift?shift_no=`。

```bash
# 三红转绿：退蜜写口 / 齐套灯三拒因 / 并发单轨
python -m pytest tests/test_wc_f09_rj_a.py tests/test_wc_f09_rj_b.py tests/test_wc_f09_rj_c.py
# 两路抢退蜜封存的并发夹具（通过退出码 0）
python race_wc_reject_09.py
```

```powershell
cd claude-workspace/scripts
python _smoke_lab_access.py --dir ..\cc-waxcomb-lab --keep-up
```
