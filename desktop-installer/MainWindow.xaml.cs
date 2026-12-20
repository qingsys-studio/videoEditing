using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows;
using System.Windows.Interop;
using Microsoft.Win32;

namespace ClipForgeStudioSetup;

public partial class MainWindow : Window
{
    private const int DwmwaUseImmersiveDarkMode = 20;
    private bool _installed;
    private string _installedExePath = "";

    [DllImport("dwmapi.dll", PreserveSig = true)]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

    public MainWindow()
    {
        InitializeComponent();
        SourceInitialized += (_, _) => EnableDarkTitleBar();
        InstallPathBox.Text = ResolveDefaultInstallDir();
        var ver = Assembly.GetExecutingAssembly().GetName().Version;
        if (ver != null)
        {
            VersionSubtitle.Text = $"AI 视频导演台 · 独立桌面应用安装包 (v{ver.Major}.{ver.Minor}.{ver.Build})";
        }
    }

    private void EnableDarkTitleBar()
    {
        try
        {
            var hwnd = new WindowInteropHelper(this).Handle;
            if (hwnd != IntPtr.Zero)
            {
                int useDark = 1;
                _ = DwmSetWindowAttribute(hwnd, DwmwaUseImmersiveDarkMode, ref useDark, sizeof(int));
            }
        }
        catch
        {
            // ignore
        }
    }

    private static string ResolveDefaultInstallDir()
    {
        if (Directory.Exists(@"D:\"))
        {
            return @"D:\soft\ClipForgeStudio";
        }
        var localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        return Path.Combine(localAppData, "ClipForgeStudio");
    }

    private void BrowseButton_Click(object sender, RoutedEventArgs e)
    {
        var dlg = new OpenFolderDialog
        {
            Title = "选择 ClipForge Studio 安装目录",
            Multiselect = false,
        };
        if (dlg.ShowDialog(this) == true && !string.IsNullOrWhiteSpace(dlg.FolderName))
        {
            InstallPathBox.Text = dlg.FolderName;
        }
    }

    private void CancelButton_Click(object sender, RoutedEventArgs e)
    {
        Close();
    }

    private async void InstallButton_Click(object sender, RoutedEventArgs e)
    {
        if (_installed)
        {
            if (LaunchAfterCheck.IsChecked == true && File.Exists(_installedExePath))
            {
                Process.Start(new ProcessStartInfo
                {
                    FileName = _installedExePath,
                    WorkingDirectory = Path.GetDirectoryName(_installedExePath) ?? "",
                    UseShellExecute = true,
                });
            }
            Close();
            return;
        }

        var targetDir = InstallPathBox.Text.Trim();
        if (string.IsNullOrWhiteSpace(targetDir))
        {
            MessageBox.Show(this, "请指定有效的安装目录。", "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        InstallButton.IsEnabled = false;
        BrowseButton.IsEnabled = false;
        InstallPathBox.IsEnabled = false;
        var createDesktop = DesktopShortcutCheck.IsChecked == true;
        var createStartMenu = StartMenuCheck.IsChecked == true;

        try
        {
            Directory.CreateDirectory(targetDir);
            var asm = Assembly.GetExecutingAssembly();
            using var resStream = asm.GetManifestResourceStream("ClipForgeStudio.payload.zip")
                ?? throw new InvalidOperationException("安装包内缺少嵌入的应用负载 (payload.zip)。");

            await Task.Run(() =>
            {
                using var archive = new ZipArchive(resStream, ZipArchiveMode.Read);
                var entries = archive.Entries.Where(en => !string.IsNullOrEmpty(en.Name)).ToList();
                int total = Math.Max(1, entries.Count);
                int done = 0;

                foreach (var entry in entries)
                {
                    var destPath = Path.GetFullPath(Path.Combine(targetDir, entry.FullName));
                    var destFullRoot = Path.GetFullPath(targetDir);
                    if (!destPath.StartsWith(destFullRoot, StringComparison.OrdinalIgnoreCase))
                    {
                        continue;
                    }
                    var parent = Path.GetDirectoryName(destPath);
                    if (!string.IsNullOrEmpty(parent))
                    {
                        Directory.CreateDirectory(parent);
                    }
                    entry.ExtractToFile(destPath, overwrite: true);
                    done++;
                    int pct = (int)Math.Round(done * 90.0 / total);
                    Dispatcher.Invoke(() =>
                    {
                        InstallProgress.Value = pct;
                        StatusText.Text = $"正在解压 ({done}/{total}): {entry.FullName}";
                    });
                }
            });

            _installedExePath = Path.Combine(targetDir, "ClipForgeStudio.exe");
            Dispatcher.Invoke(() =>
            {
                InstallProgress.Value = 94;
                StatusText.Text = "正在写入快捷方式与卸载脚本...";
            });

            WriteUninstallScripts(targetDir);
            if (createDesktop)
            {
                var desktopLnk = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
                    "ClipForge Studio.lnk");
                CreateWindowsShortcut(desktopLnk, _installedExePath, targetDir, "ClipForge Studio AI 视频导演台");
            }
            if (createStartMenu)
            {
                var startMenuDir = Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.Programs),
                    "ClipForge Studio");
                Directory.CreateDirectory(startMenuDir);
                CreateWindowsShortcut(
                    Path.Combine(startMenuDir, "ClipForge Studio.lnk"),
                    _installedExePath,
                    targetDir,
                    "ClipForge Studio AI 视频导演台");
                CreateWindowsShortcut(
                    Path.Combine(startMenuDir, "卸载 ClipForge Studio.lnk"),
                    Path.Combine(targetDir, "Uninstall.bat"),
                    targetDir,
                    "卸载 ClipForge Studio");
            }

            InstallProgress.Value = 100;
            StatusText.Text = $"安装完成！已部署至 {targetDir}";
            _installed = true;
            InstallButton.Content = "完成";
            InstallButton.IsEnabled = true;
            CancelButton.Visibility = Visibility.Collapsed;
        }
        catch (Exception ex)
        {
            StatusText.Text = $"安装失败：{ex.Message}";
            MessageBox.Show(this, ex.Message, "安装失败", MessageBoxButton.OK, MessageBoxImage.Error);
            InstallButton.IsEnabled = true;
            BrowseButton.IsEnabled = true;
            InstallPathBox.IsEnabled = true;
        }
    }

    private static void CreateWindowsShortcut(string shortcutPath, string targetPath, string workingDir, string description)
    {
        var ps = $"$ws = New-Object -ComObject WScript.Shell; " +
                 $"$s = $ws.CreateShortcut('{shortcutPath.Replace("'", "''")}'); " +
                 $"$s.TargetPath = '{targetPath.Replace("'", "''")}'; " +
                 $"$s.WorkingDirectory = '{workingDir.Replace("'", "''")}'; " +
                 $"$s.IconLocation = '{targetPath.Replace("'", "''")},0'; " +
                 $"$s.Description = '{description.Replace("'", "''")}'; " +
                 $"$s.Save()";
        var psi = new ProcessStartInfo
        {
            FileName = "powershell.exe",
            Arguments = $"-NoProfile -ExecutionPolicy Bypass -Command \"{ps}\"",
            UseShellExecute = false,
            CreateNoWindow = true,
        };
        using var proc = Process.Start(psi);
        proc?.WaitForExit(5000);
    }

    private static void WriteUninstallScripts(string targetDir)
    {
        var psScript = """
$ErrorActionPreference = 'SilentlyContinue'
$installDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Get-Process -Name 'ClipForgeStudio' | Stop-Process -Force
$desktopLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'ClipForge Studio.lnk'
$startMenuDir = Join-Path ([Environment]::GetFolderPath('Programs')) 'ClipForge Studio'
if (Test-Path $desktopLnk) { Remove-Item -Force $desktopLnk }
if (Test-Path $startMenuDir) { Remove-Item -Recurse -Force $startMenuDir }
Write-Host "已移除快捷方式，正在清理安装目录: $installDir"
Start-Process cmd.exe -ArgumentList "/c timeout /t 2 /nobreak >nul & rmdir /s /q `"$installDir`"" -WindowStyle Hidden
""";
        File.WriteAllText(Path.Combine(targetDir, "Uninstall-ClipForgeStudio.ps1"), psScript, new UTF8Encoding(false));
        var bat = "@echo off\r\nchcp 65001 >nul\r\npowershell -NoProfile -ExecutionPolicy Bypass -File \"%~dp0Uninstall-ClipForgeStudio.ps1\"\r\necho ClipForge Studio 已卸载。\r\npause\r\n";
        File.WriteAllText(Path.Combine(targetDir, "Uninstall.bat"), bat, new UTF8Encoding(false));
    }
}
