using System.Windows;

namespace ClipForgeStudio;

public partial class App : Application
{
    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);
        if (e.Args.Length > 0 && (
                string.Equals(e.Args[0], "--spike-render", StringComparison.OrdinalIgnoreCase) ||
                string.Equals(e.Args[0], "--render-spec", StringComparison.OrdinalIgnoreCase)))
        {
            ShutdownMode = ShutdownMode.OnExplicitShutdown;
            var opt = ParseSpikeArgs(e.Args);
            var renderer = new OffscreenSpikeRenderer();
            int code = await renderer.RunAsync(opt);
            Shutdown(code);
            return;
        }

        var win = new MainWindow();
        MainWindow = win;
        win.Show();
    }

    private static OffscreenSpikeRenderer.SpikeOptions ParseSpikeArgs(string[] args)
    {
        string GetArg(string name, string fallback)
        {
            for (int i = 1; i < args.Length - 1; i++)
            {
                if (string.Equals(args[i], name, StringComparison.OrdinalIgnoreCase))
                {
                    return args[i + 1];
                }
            }
            return fallback;
        }

        int GetInt(string name, int fallback)
            => int.TryParse(GetArg(name, fallback.ToString()), out var v) ? v : fallback;

        return new OffscreenSpikeRenderer.SpikeOptions(
            StageDistDir: GetArg("--stage-dist", ""),
            OutputMp4: GetArg("--out", "spike_out.mp4"),
            FfmpegBin: GetArg("--ffmpeg", "ffmpeg"),
            FrameCount: GetInt("--frames", 30),
            Fps: GetInt("--fps", 30),
            Width: GetInt("--width", 1920),
            Height: GetInt("--height", 1080),
            SceneKind: GetArg("--scene", "spike_hybrid"),
            ReportJsonPath: GetArg("--report", ""),
            SpecJsonPath: GetArg("--spec-file", ""),
            AssetBaseUrl: GetArg("--asset-base", "")
        );
    }
}
