# MSIX 打包工具（tools/msix）

不依赖完整 Windows SDK / 管理员权限的 MSIX 构建链，产出
`TuanziPet-1.7.0-x64.msix`（团子 + 小绿 + 大虎全家福，FullTrust 桌面应用）。

## 文件

| 文件 | 说明 |
|---|---|
| `build_msix.py` | 打包主脚本：暂存 payload → makeappx pack → jsign 签名 |
| `extract_icons.py` | 从旧版 MSIX 提取商店图标（一次性，已生成到 assets/） |
| `assets/` | StoreLogo / Square44 / Square150 图标 |
| `sdktools/` | NuGet 包 `Microsoft.Windows.SDK.BuildTools` 的 x64 目录（makeappx.exe 等） |
| `jsign-7.6.jar` | 签名工具（github.com/ebourg/jsign/releases，Java 运行） |
| `keys/TuanziPet.pfx` | 自签名证书 CN=TuanziPet + 私钥（与证书存储里的同一个，仅本机签名用） |

## 构建

```powershell
python tools/msix/build_msix.py [输出.msix]
```

可选环境变量：`TUANZIPET_CERT_THUMB`（证书指纹，默认 CN=TuanziPet）、
`TUANZIPET_KEY_ALIAS`（pfx 别名，默认已内置）、`TUANZIPET_JAVA`（java 路径）。

## 工具链来源

- `sdktools/`：<https://www.nuget.org/packages/Microsoft.Windows.SDK.BuildTools>
  （下载 .nupkg 后把 `bin/<ver>/x64/` 解压进来；signtool 需要系统注册
  AppxSip 才能签 MSIX，所以这里改用 jsign）
- `jsign-7.6.jar`：<https://github.com/ebourg/jsign/releases>
- 证书：本机证书存储 `Cert:\CurrentUser\My`（CN=TuanziPet，2036 年到期），
  需先导出 pfx：
  ```powershell
  $c = Get-ChildItem Cert:\CurrentUser\My\<指纹>
  [IO.File]::WriteAllBytes('tools/msix/keys/TuanziPet.pfx', $c.Export('Pfx', 'temp123'))
  ```

## 安装验证

```powershell
Add-AppxPackage -Path TuanziPet-1.7.0-x64.msix   # 需要证书已在 TrustedPeople
Get-AppxPackage David312.TuanziPet                # 应显示 1.7.0.0
Remove-AppxPackage David312.TuanziPet             # 卸载
```

伙伴联动验证：包内 pet.exe 会按清单旁的 小绿.exe / 大虎.exe 召唤伙伴
（外部进程不能直接运行包内未声明的 exe，但从包内派生没问题）。

## 注意

- MSIX 与「团子桌宠_安装包.zip」互不影响：同一台电脑建议只装一种，
  避免两套进程打架（单实例互斥会拦住第二只团子）。
- 更新包时 Version 必须递增（如 1.7.0.0 → 1.7.1.0），改 `build_msix.py`
  顶部的 `VERSION` 即可；Identity 不变才能平滑升级。
