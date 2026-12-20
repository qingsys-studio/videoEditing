using System.Diagnostics;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using Microsoft.Web.WebView2.Core;
using Microsoft.Win32;

namespace ClipForgeStudio;

public partial class MainWindow : Window
{
    private const int DwmwaUseImmersiveDarkMode = 20;

    [DllImport("dwmapi.dll", PreserveSig = true)]
    private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

    private Process? _backendProcess;
    private int _backendPort;
    private string _uiDistDir = "";
    private string _engineCliPath = "";
    private string _engineWorkDir = "";
    private readonly HttpClient _http = new() { Timeout = TimeSpan.FromSeconds(2) };

    public MainWindow()
    {
        InitializeComponent();
        Icon = CreateStudioWindowIcon();
        SourceInitialized += (_, _) => EnableDarkTitleBar();
        Loaded += MainWindow_Loaded;
        Closing += MainWindow_Closing;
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
            // 非 Windows 10 1809+ 忽略暗色标题栏
        }
    }

    private static ImageSource CreateStudioWindowIcon()
    {
        var visual = new DrawingVisual();
        using (var dc = visual.RenderOpen())
        {
            var bgBrush = new LinearGradientBrush(
                Color.FromRgb(15, 23, 42),
                Color.FromRgb(26, 38, 60),
                45);
            dc.DrawRoundedRectangle(bgBrush, new Pen(new SolidColorBrush(Color.FromRgb(56, 189, 248)), 2.5),
                new Rect(2, 2, 60, 60), 14, 14);

            var playGeo = new PathGeometry();
            var fig = new PathFigure { StartPoint = new Point(24, 18), IsClosed = true };
            fig.Segments.Add(new LineSegment(new Point(47, 32), true));
            fig.Segments.Add(new LineSegment(new Point(24, 46), true));
            playGeo.Figures.Add(fig);
            dc.DrawGeometry(new SolidColorBrush(Color.FromRgb(56, 189, 248)), null, playGeo);
        }

        var bmp = new RenderTargetBitmap(64, 64, 96, 96, PixelFormats.Pbgra32);
        bmp.Render(visual);
        bmp.Freeze();
        return bmp;
    }

    /// <summary>
    /// 双模路径解析：
    /// 1. 安装态优先：AppContext.BaseDirectory\ui\index.html 与 AppContext.BaseDirectory\engine\cli.py
    /// 2. 开发态回退：向上查找仓库根目录的 desktop-ui\dist 与 source\payload\video-workflow\cli.py
    /// </summary>
    private (string UiDistDir, string EngineCliPath, string EngineWorkDir) ResolveRuntimePaths()
    {
        var baseDir = AppContext.BaseDirectory;
        var installedUi = Path.Combine(baseDir, "ui");
        var installedCli = Path.Combine(baseDir, "engine", "cli.py");
        if (File.Exists(Path.Combine(installedUi, "index.html")) && File.Exists(installedCli))
        {
            return (installedUi, installedCli, baseDir);
        }

        var cur = new DirectoryInfo(baseDir);
        while (cur != null)
        {
            var devCli = Path.Combine(cur.FullName, "source", "payload", "video-workflow", "cli.py");
            var devUi = Path.Combine(cur.FullName, "desktop-ui", "dist");
            if (File.Exists(devCli) && File.Exists(Path.Combine(devUi, "index.html")))
            {
                return (devUi, devCli, cur.FullName);
            }
            cur = cur.Parent;
        }

        throw new DirectoryNotFoundException(
            $"未找到安装态目录 (ui\\index.html + engine\\cli.py) 或开发态仓库根目录。当前目录: {baseDir}");
    }

    private static int FindFreeTcpPort()
    {
        using var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        int port = ((IPEndPoint)listener.LocalEndpoint).Port;
        listener.Stop();
        return port;
    }

    private static string? ResolveDefaultWorkspaceArg()
    {
        var args = Environment.GetCommandLineArgs();
        for (int i = 1; i < args.Length - 1; i++)
        {
            if (string.Equals(args[i], "--workspace", StringComparison.OrdinalIgnoreCase) &&
                Directory.Exists(args[i + 1]))
            {
                return args[i + 1];
            }
        }
        // 新安装/默认启动保持纯净空白态，不自动加载任何硬编码演示目录
        return null;
    }

    private async Task StartPythonBackendAsync()
    {
        (_uiDistDir, _engineCliPath, _engineWorkDir) = ResolveRuntimePaths();
        _backendPort = FindFreeTcpPort();
        var defaultWs = ResolveDefaultWorkspaceArg();

        var psi = new ProcessStartInfo
        {
            FileName = "python",
            WorkingDirectory = _engineWorkDir,
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
        };
        psi.ArgumentList.Add(_engineCliPath);
        psi.ArgumentList.Add("serve");
        psi.ArgumentList.Add("--host");
        psi.ArgumentList.Add("127.0.0.1");
        psi.ArgumentList.Add("--port");
        psi.ArgumentList.Add(_backendPort.ToString());
        if (!string.IsNullOrWhiteSpace(defaultWs))
        {
            psi.ArgumentList.Add("--workspace");
            psi.ArgumentList.Add(defaultWs);
        }

        var stderrTail = new System.Text.StringBuilder();
        _backendProcess = Process.Start(psi)
            ?? throw new InvalidOperationException("无法启动 Python 导演引擎进程");

        // 对称异步排空 StandardOutput 与 StandardError，彻底消除管道缓冲区写满挂死后端的隐患
        _ = Task.Run(async () =>
        {
            try
            {
                while (_backendProcess != null && !_backendProcess.HasExited)
                {
                    _ = await _backendProcess.StandardOutput.ReadLineAsync();
                }
            }
            catch { /* ignore */ }
        });
        _ = Task.Run(async () =>
        {
            try
            {
                while (_backendProcess != null && !_backendProcess.HasExited)
                {
                    var line = await _backendProcess.StandardError.ReadLineAsync();
                    if (line == null) break;
                    lock (stderrTail)
                    {
                        if (stderrTail.Length > 4000) stderrTail.Remove(0, stderrTail.Length - 2000);
                        stderrTail.AppendLine(line);
                    }
                }
            }
            catch { /* ignore */ }
        });

        var healthUrl = $"http://127.0.0.1:{_backendPort}/api/health";
        for (int attempt = 0; attempt < 40; attempt++)
        {
            if (_backendProcess.HasExited)
            {
                string err;
                lock (stderrTail)
                {
                    err = stderrTail.ToString();
                }
                throw new InvalidOperationException($"Python 引擎异常退出 (code={_backendProcess.ExitCode}): {err}");
            }
            try
            {
                using var resp = await _http.GetAsync(healthUrl);
                if (resp.IsSuccessStatusCode)
                {
                    return;
                }
            }
            catch
            {
                // 等待服务监听就绪
            }
            await Task.Delay(250);
        }

        throw new TimeoutException($"等待本地 Python 导演引擎就绪超时 ({healthUrl})");
    }

    private async void MainWindow_Loaded(object sender, RoutedEventArgs e)
    {
        try
        {
            SplashStatusText.Text = "正在启动本地 Python 视频导演引擎...";
            await StartPythonBackendAsync();

            SplashStatusText.Text = "正在初始化 WebView2 导演台界面...";
            var userDataDir = Path.Combine(AppContext.BaseDirectory, "webview2-userdata");
            Directory.CreateDirectory(userDataDir);
            var env = await CoreWebView2Environment.CreateAsync(null, userDataDir);
            await StudioWebView.EnsureCoreWebView2Async(env);

            var core = StudioWebView.CoreWebView2;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = true;

            core.SetVirtualHostNameToFolderMapping(
                "app.clipforge.local",
                _uiDistDir,
                CoreWebView2HostResourceAccessKind.Allow);

            var apiBase = $"http://127.0.0.1:{_backendPort}";
            await core.AddScriptToExecuteOnDocumentCreatedAsync(
                $"window.__CLIPFORGE_API_BASE__ = {JsonSerializer.Serialize(apiBase)};" +
                "window.__CLIPFORGE_IS_DESKTOP__ = true;");

            core.WebMessageReceived += Core_WebMessageReceived;
            core.NavigationCompleted += (_, _) =>
            {
                SplashOverlay.Visibility = Visibility.Collapsed;
                StudioWebView.Visibility = Visibility.Visible;
            };

            core.Navigate("https://app.clipforge.local/index.html");
        }
        catch (Exception ex)
        {
            SplashStatusText.Text = $"启动失败：{ex.Message}";
            MessageBox.Show(this, ex.Message, "ClipForge Studio 启动错误", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }

    private void Core_WebMessageReceived(object? sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        try
        {
            using var doc = JsonDocument.Parse(e.WebMessageAsJson);
            var root = doc.RootElement;
            var msgType = root.TryGetProperty("type", out var tp) ? tp.GetString() : "";
            var target = root.TryGetProperty("target", out var tg) ? tg.GetString() : "";

            if (msgType == "pick_folder")
            {
                var dlgTitle = target switch
                {
                    "media" => "选择素材目录 (media)",
                    "motion_studio" => "选择 MotionStudio 渲染器目录 (包含 cli.mjs)",
                    _ => "选择生产工作空间目录",
                };
                var dlg = new OpenFolderDialog
                {
                    Title = dlgTitle,
                    Multiselect = false,
                };
                if (dlg.ShowDialog(this) == true && !string.IsNullOrWhiteSpace(dlg.FolderName))
                {
                    SendDialogResult(target ?? "", dlg.FolderName);
                }
            }
            else if (msgType == "pick_file")
            {
                var dlg = new OpenFileDialog
                {
                    Title = "选择项目背景文档 (Markdown / Text)",
                    Filter = "项目背景文档 (*.md;*.txt;*.yaml;*.yml)|*.md;*.txt;*.yaml;*.yml|所有文件 (*.*)|*.*",
                    Multiselect = false,
                };
                if (dlg.ShowDialog(this) == true && !string.IsNullOrWhiteSpace(dlg.FileName))
                {
                    SendDialogResult(target ?? "", dlg.FileName);
                }
            }
            else if (msgType == "open_in_explorer")
            {
                var filePath = root.TryGetProperty("path", out var fp) ? fp.GetString() : "";
                if (!string.IsNullOrWhiteSpace(filePath) && File.Exists(filePath))
                {
                    Process.Start(new ProcessStartInfo
                    {
                        FileName = "explorer.exe",
                        Arguments = $"/select,\"{filePath}\"",
                        UseShellExecute = true,
                    });
                }
            }
        }
        catch (Exception ex)
        {
            Debug.WriteLine($"WebMessageReceived error: {ex}");
        }
    }

    private void SendDialogResult(string target, string selectedPath)
    {
        var json = JsonSerializer.Serialize(new
        {
            type = "dialog_result",
            target,
            path = selectedPath,
        });
        StudioWebView.CoreWebView2?.PostWebMessageAsJson(json);
    }

    private void MainWindow_Closing(object? sender, System.ComponentModel.CancelEventArgs e)
    {
        try
        {
            if (_backendProcess != null && !_backendProcess.HasExited)
            {
                _backendProcess.Kill(entireProcessTree: true);
                _backendProcess.WaitForExit(2000);
            }
        }
        catch
        {
            // ignore cleanup errors on shutdown
        }
        finally
        {
            _backendProcess?.Dispose();
            _backendProcess = null;
        }
    }
}
