using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Media;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;

namespace ClipForgeStudio;

/// <summary>
/// Phase B0 离屏 WebView2 确定性步进抓帧器（独立屏幕外无边框宿主窗 + CDP 完整合成层 + FFmpeg bt709 直灌）。
/// </summary>
public sealed class OffscreenSpikeRenderer
{
    public sealed record SpikeOptions(
        string StageDistDir,
        string OutputMp4,
        string FfmpegBin,
        int FrameCount,
        int Fps,
        int Width,
        int Height,
        string SceneKind,
        string ReportJsonPath,
        string SpecJsonPath = "",
        string AssetBaseUrl = ""
    );

    public async Task<int> RunAsync(SpikeOptions opt)
    {
        var totalSw = Stopwatch.StartNew();
        var stageDir = Path.GetFullPath(opt.StageDistDir);
        var outMp4 = Path.GetFullPath(opt.OutputMp4);
        Directory.CreateDirectory(Path.GetDirectoryName(outMp4)!);

        var userDataDir = Path.Combine(
            Path.GetTempPath(),
            "ClipForgeStudio_OffscreenSpike_" + Guid.NewGuid().ToString("N")[..8]);
        Directory.CreateDirectory(userDataDir);

        var hostWin = new Window
        {
            Title = "ClipForge Offscreen Render Host",
            WindowStyle = WindowStyle.None,
            ResizeMode = ResizeMode.NoResize,
            ShowInTaskbar = false,
            ShowActivated = false,
            AllowsTransparency = false,
            Background = new SolidColorBrush(Color.FromRgb(11, 15, 23)),
            Left = -32000,
            Top = -32000,
            Width = opt.Width,
            Height = opt.Height,
        };

        var webView = new WebView2
        {
            Width = opt.Width,
            Height = opt.Height,
            HorizontalAlignment = HorizontalAlignment.Left,
            VerticalAlignment = VerticalAlignment.Top,
        };
        hostWin.Content = webView;
        hostWin.Show();

        // 根据宿主机 DPI 校正逻辑宽高，防止 125%/150% 系统缩放导致画面裁切或模糊
        var dpi = VisualTreeHelper.GetDpi(hostWin);
        hostWin.Width = opt.Width / dpi.DpiScaleX;
        hostWin.Height = opt.Height / dpi.DpiScaleY;
        webView.Width = hostWin.Width;
        webView.Height = hostWin.Height;

        Process? ffmpeg = null;
        try
        {
            var envOptions = new CoreWebView2EnvironmentOptions(
                "--disable-background-timer-throttling " +
                "--disable-renderer-backgrounding " +
                "--disable-features=CalculateNativeWinOcclusion " +
                "--force-device-scale-factor=1");
            var env = await CoreWebView2Environment.CreateAsync(null, userDataDir, envOptions);
            await webView.EnsureCoreWebView2Async(env);

            var core = webView.CoreWebView2;
            core.SetVirtualHostNameToFolderMapping(
                "stage.clipforge.local",
                stageDir,
                CoreWebView2HostResourceAccessKind.Allow);

            // 锁定精确 1920x1080 @ dpr=1 视口
            var metricsJson = JsonSerializer.Serialize(new
            {
                width = opt.Width,
                height = opt.Height,
                deviceScaleFactor = 1,
                mobile = false,
            });
            await core.CallDevToolsProtocolMethodAsync("Emulation.setDeviceMetricsOverride", metricsJson);

            var navTcs = new TaskCompletionSource<bool>();
            core.NavigationCompleted += (_, e) => navTcs.TrySetResult(e.IsSuccess);
            core.Navigate("https://stage.clipforge.local/index.html");
            var navOk = await navTcs.Task.WaitAsync(TimeSpan.FromSeconds(20));
            if (!navOk)
            {
                throw new InvalidOperationException("离屏 WebView2 加载 stage-runtime 失败");
            }

            // 等待 window.__clipforge 就绪
            await WaitForBridgeReadyAsync(core, TimeSpan.FromSeconds(15));

            string loadSpec;
            if (!string.IsNullOrWhiteSpace(opt.SpecJsonPath) && File.Exists(opt.SpecJsonPath))
            {
                loadSpec = await File.ReadAllTextAsync(opt.SpecJsonPath);
            }
            else
            {
                loadSpec = JsonSerializer.Serialize(new
                {
                    sceneKind = opt.SceneKind,
                    width = opt.Width,
                    height = opt.Height,
                    fps = opt.Fps,
                    durationInFrames = opt.FrameCount,
                });
            }
            var assetBaseLit = JsonSerializer.Serialize(opt.AssetBaseUrl ?? "");
            await EvalAsyncScriptAsync(core, $"window.__clipforge.loadScene({loadSpec}, {assetBaseLit})", TimeSpan.FromSeconds(15));

            // 启动 FFmpeg 接收完整合成层 100% 无损 PNG 二进制管道（彻底消除 JPEG 4:2:0 锯齿与压缩噪点）
            var ffArgs =
                $"-y -hide_banner -loglevel error " +
                $"-f image2pipe -vcodec png -framerate {opt.Fps} -i pipe:0 " +
                $"-vf \"scale={opt.Width}:{opt.Height}:out_color_matrix=bt709\" " +
                $"-c:v libx264 -preset veryfast -crf 17 -pix_fmt yuv420p " +
                $"-color_primaries bt709 -color_trc bt709 -colorspace bt709 " +
                $"-movflags +faststart \"{outMp4}\"";

            ffmpeg = new Process
            {
                StartInfo = new ProcessStartInfo
                {
                    FileName = opt.FfmpegBin,
                    Arguments = ffArgs,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardInput = true,
                    RedirectStandardError = true,
                },
            };
            ffmpeg.Start();
            var stderrTask = ffmpeg.StandardError.ReadToEndAsync();

            var captureSw = Stopwatch.StartNew();
            long peakMemoryBytes = 0;
            long totalFrameBytes = 0;

            var cdpCaptureParams = JsonSerializer.Serialize(new
            {
                format = "png",
                fromSurface = true,
                clip = new { x = 0, y = 0, width = opt.Width, height = opt.Height, scale = 1 },
            });

            var stdin = ffmpeg.StandardInput.BaseStream;
            Task prevWriteTask = Task.CompletedTask;
            for (int f = 0; f < opt.FrameCount; f++)
            {
                double t = (double)f / opt.Fps;
                await EvalAsyncScriptAsync(core, $"window.__clipforge.renderAt({t:F6})", TimeSpan.FromSeconds(5));

                var rawCdp = await core
                    .CallDevToolsProtocolMethodAsync("Page.captureScreenshot", cdpCaptureParams)
                    .WaitAsync(TimeSpan.FromSeconds(5));
                using var doc = JsonDocument.Parse(rawCdp);
                var b64 = doc.RootElement.GetProperty("data").GetString() ?? "";
                var frameBytes = Convert.FromBase64String(b64);
                totalFrameBytes += frameBytes.Length;
                await prevWriteTask;
                prevWriteTask = stdin.WriteAsync(frameBytes).AsTask();

                using var curProc = Process.GetCurrentProcess();
                if (curProc.WorkingSet64 > peakMemoryBytes)
                {
                    peakMemoryBytes = curProc.WorkingSet64;
                }
            }

            await prevWriteTask;
            await stdin.FlushAsync();
            stdin.Close();
            await ffmpeg.WaitForExitAsync();
            var ffErr = await stderrTask;
            if (ffmpeg.ExitCode != 0)
            {
                throw new InvalidOperationException($"FFmpeg 编码失败 (code={ffmpeg.ExitCode}): {ffErr}");
            }

            captureSw.Stop();
            totalSw.Stop();

            double avgMs = captureSw.Elapsed.TotalMilliseconds / Math.Max(1, opt.FrameCount);
            double est1MinSec = (avgMs * 1800.0) / 1000.0;
            var report = new
            {
                ok = true,
                scene_kind = opt.SceneKind,
                width = opt.Width,
                height = opt.Height,
                fps = opt.Fps,
                frames = opt.FrameCount,
                total_elapsed_sec = Math.Round(totalSw.Elapsed.TotalSeconds, 3),
                capture_elapsed_sec = Math.Round(captureSw.Elapsed.TotalSeconds, 3),
                avg_ms_per_frame = Math.Round(avgMs, 2),
                est_1min_1080p30_sec = Math.Round(est1MinSec, 2),
                host_peak_working_set_mb = Math.Round(peakMemoryBytes / (1024.0 * 1024.0), 2),
                avg_png_frame_kb = Math.Round((totalFrameBytes / (double)Math.Max(1, opt.FrameCount)) / 1024.0, 1),
                output_mp4 = outMp4,
                output_bytes = new FileInfo(outMp4).Length,
            };

            if (!string.IsNullOrWhiteSpace(opt.ReportJsonPath))
            {
                Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(opt.ReportJsonPath))!);
                await File.WriteAllTextAsync(
                    opt.ReportJsonPath,
                    JsonSerializer.Serialize(report, new JsonSerializerOptions { WriteIndented = true }));
            }
            return 0;
        }
        catch (Exception ex)
        {
            if (!string.IsNullOrWhiteSpace(opt.ReportJsonPath))
            {
                Directory.CreateDirectory(Path.GetDirectoryName(Path.GetFullPath(opt.ReportJsonPath))!);
                await File.WriteAllTextAsync(
                    opt.ReportJsonPath,
                    JsonSerializer.Serialize(new { ok = false, error = ex.ToString() }, new JsonSerializerOptions { WriteIndented = true }));
            }
            return 1;
        }
        finally
        {
            try { if (ffmpeg is { HasExited: false }) ffmpeg.Kill(entireProcessTree: true); } catch { }
            try { hostWin.Close(); } catch { }
            try { Directory.Delete(userDataDir, recursive: true); } catch { }
        }
    }

    private static async Task WaitForBridgeReadyAsync(CoreWebView2 core, TimeSpan timeout)
    {
        var sw = Stopwatch.StartNew();
        while (sw.Elapsed < timeout)
        {
            var res = await core.ExecuteScriptAsync("Boolean(window.__clipforge && window.__clipforge.ready)");
            if (string.Equals(res.Trim(), "true", StringComparison.OrdinalIgnoreCase))
            {
                return;
            }
            await Task.Delay(50);
        }
        throw new TimeoutException("等待 window.__clipforge.ready 超时");
    }

    private static async Task EvalAsyncScriptAsync(CoreWebView2 core, string jsPromiseExpr, TimeSpan timeout)
    {
        // 利用 CDP Runtime.evaluate(awaitPromise=true) 原生等待 JS Promise 完成，避免轮询延迟
        var payload = JsonSerializer.Serialize(new
        {
            expression = jsPromiseExpr,
            awaitPromise = true,
            returnByValue = true,
        });
        var raw = await core.CallDevToolsProtocolMethodAsync("Runtime.evaluate", payload).WaitAsync(timeout);
        using var doc = JsonDocument.Parse(raw);
        if (doc.RootElement.TryGetProperty("exceptionDetails", out var exDetail))
        {
            throw new InvalidOperationException($"舞台脚本执行异常: {exDetail}");
        }
    }
}
