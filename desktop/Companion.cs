using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using Microsoft.Win32;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class Companion : Form {
    const string Origin = "https://companion.invalid/";
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const string Product = "VR Agent Companion";
    static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    readonly string bridge = Path.GetFullPath(Path.Combine(Root, @"..\..\bridge"));
    readonly WebView2 view = new WebView2 { Dock = DockStyle.Fill };
    readonly NotifyIcon tray = new NotifyIcon();
    readonly JavaScriptSerializer json = new JavaScriptSerializer();
    Process child;
    bool quitting, starting, mini;
    Rectangle normal;
    readonly bool smoke = Array.IndexOf(Environment.GetCommandLineArgs(), "--preview") >= 0;

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool SetProcessDPIAware();

    [STAThread]
    static void Main() {
        SetProcessDPIAware();
        bool first;
        using (var signal = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\VRCompanion.Show", out first)) {
            if (!first) { signal.Set(); return; }
            using (var app = new Companion()) {
                var handle = app.Handle;
                var wait = ThreadPool.RegisterWaitForSingleObject(signal, (s,t) => app.Post(app.Restore), null, -1, false);
                Application.Run(app);
                wait.Unregister(null);
            }
        }
    }

    void Post(Action call) {
        if (!IsDisposed && IsHandleCreated) BeginInvoke(call);
    }

    Companion() {
        Text = Product;
        StartPosition = FormStartPosition.CenterScreen;
        MinimumSize = new Size(940, 665);
        ClientSize = new Size(1150, 740);
        if (smoke) { Opacity = 0.01; ShowInTaskbar = false; }
        Controls.Add(view);
        var menu = new ContextMenuStrip();
        menu.Items.Add("打开控制台", null, (s,e) => Restore());
        menu.Items.Add("退出并停止服务", null, (s,e) => Quit());
        tray.ContextMenuStrip = menu;
        tray.Text = Product;
        Icon = System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        tray.Icon = Icon;
        tray.DoubleClick += (s,e) => Restore();
        tray.Visible = !smoke;
        FormClosing += (s,e) => {
            if (!quitting && e.CloseReason == CloseReason.UserClosing) { e.Cancel = true; Hide(); }
        };
        FormClosed += (s,e) => { tray.Dispose(); Stop(); };
        Shown += async (s,e) => {
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "--tray") >= 0) Hide();
            try {
                var data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "VRCompanion", "WebView");
                var env = await CoreWebView2Environment.CreateAsync(null, data);
                await view.EnsureCoreWebView2Async(env);
                using (var graphics = CreateGraphics()) view.ZoomFactor = 96.0 / graphics.DpiX;
                var web = view.CoreWebView2;
                web.Settings.IsZoomControlEnabled = false;
                web.Settings.AreDefaultContextMenusEnabled = false;
                web.Settings.AreDevToolsEnabled = false;
                web.Settings.AreBrowserAcceleratorKeysEnabled = false;
                web.Settings.IsSwipeNavigationEnabled = false;
                web.SetVirtualHostNameToFolderMapping("companion.invalid", Path.Combine(Root,"ui"), CoreWebView2HostResourceAccessKind.Deny);
                web.NavigationStarting += (o,n) => n.Cancel = n.Uri != Origin + "index.html";
                web.NewWindowRequested += (o,n) => n.Handled = true;
                web.WebMessageReceived += async (o,m) => {
                    if (m.Source != Origin + "index.html") return;
                    try { await Command(m.TryGetWebMessageAsString()); }
                    catch (Exception err) { Emit(new {type="warning", message=err.Message}); }
                };
                web.Navigate(Origin + "index.html");
            } catch (Exception err) { File.WriteAllText(Path.Combine(Root,"startup.log"),err.ToString()); Quit(); }
        };
    }

    void Restore() {
        if (mini) Compact(false);
        Show(); WindowState = FormWindowState.Normal; Activate();
    }

    void Compact(bool enabled) {
        if (enabled == mini) return;
        mini = enabled;
        WindowState = FormWindowState.Normal;
        if (mini) normal = Bounds;
        MinimumSize = mini ? new Size(300, 355) : new Size(940,665);
        if (mini) ClientSize = new Size(335,410); else Bounds = normal;
        TopMost = mini;
        Emit(new {type="compact", enabled=mini});
    }

    void Emit(object value) { view.CoreWebView2.PostWebMessageAsJson(json.Serialize(value)); }
    void Stop() {
        if (child == null || child.HasExited) return;
        try { child.StandardInput.WriteLine("{\"type\":\"stop\"}"); child.StandardInput.Close(); }
        catch (IOException) {}
        catch (InvalidOperationException) {}
    }
    void Quit() { quitting = true; Close(); }

    async Task Command(string raw) {
        var data = json.Deserialize<System.Collections.Generic.Dictionary<string, object>>(raw);
        var kind = (string)data["type"];
        if (kind == "mini") { Compact(!mini); return; }
        if (kind == "hide") { Hide(); return; }
        if (kind == "ready" || kind == "autorun") {
            using (var key = Registry.CurrentUser.CreateSubKey(RunKey)) {
                if (kind == "autorun") {
                    if ((bool)data["enabled"]) key.SetValue(Product, "\"" + Application.ExecutablePath + "\" --tray");
                    else key.DeleteValue(Product,false);
                }
                Emit(new {type="autorun", enabled=key.GetValue(Product)!=null});
            }
            if (kind == "autorun") return;
            if (smoke) {
                await Launch();
                await Task.Delay(8000);
                using (var file = File.Create(Path.Combine(Root,"preview.png")))
                    await view.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,file);
                Compact(true);
                await Task.Delay(1500);
                using (var file = File.Create(Path.Combine(Root,"mini.png")))
                    await view.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,file);
                Quit(); return;
            }
            if (child != null) { Emit(new {type="warning",message="请从托盘重新打开控制台"}); return; }
        }
        if (kind == "stop") { Stop(); return; }
        if (kind == "start" || kind == "ready") {
            if (starting || child != null) return;
            starting = true;
            try { await Launch(); }
            catch { child=null; Emit(new {type="stopped"}); throw; }
            finally { starting = false; }
        } else if (child != null && !child.HasExited) child.StandardInput.WriteLine(raw);
    }

    async Task Launch() {
        Emit(new {type="starting"});
        var ip = smoke ? "127.0.0.1" : await Task.Run(() => {
            var info = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
                "-NoProfile -NonInteractive -Command \"Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetProfile.NetworkCategory -eq 'Private' -and $_.NetAdapter.Status -eq 'Up' } | Sort-Object { $_.NetIPv4Interface.InterfaceMetric } | ForEach-Object { $_.IPv4Address.IPAddress } | Select-Object -First 1\"") {
                UseShellExecute=false, CreateNoWindow=true, RedirectStandardOutput=true
            };
            using (var process = Process.Start(info)) return process.StandardOutput.ReadToEnd().Trim();
        });
        if (quitting) return;
        System.Net.IPAddress parsed;
        if (!System.Net.IPAddress.TryParse(ip,out parsed)) throw new Exception("未找到可用的专用网络，请检查 Windows 网络设置。");
        var python = Path.Combine(bridge, @".venv\Scripts\python.exe");
        if (!File.Exists(python)) throw new Exception("请先在 bridge 目录运行 uv sync。");
        var config = new ProcessStartInfo(python,"-X utf8 -u desktop_host.py " + parsed) {
            WorkingDirectory=bridge, UseShellExecute=false, CreateNoWindow=true, RedirectStandardInput=true,
            RedirectStandardOutput=true, RedirectStandardError=true, StandardOutputEncoding=Encoding.UTF8,
            StandardErrorEncoding=Encoding.UTF8
        };
        var proc = new Process { StartInfo=config, EnableRaisingEvents=true };
        if (smoke) {
            config.EnvironmentVariables["NAIWA_MODE"]="local";
            config.EnvironmentVariables["PICO_WORKSPACE_ROOT"]=Root;
        }
        child = proc;
        proc.OutputDataReceived += (s,e) => {
            if (e.Data == null || !e.Data.StartsWith("@vr ")) return;
            Post(() => {
                if (child != proc) return;
                var line = e.Data.Substring(4);
                view.CoreWebView2.PostWebMessageAsJson(line);
            });
        };
        proc.ErrorDataReceived += (s,e) => {
            if (e.Data != null) try { File.AppendAllText(Path.Combine(Root,"service.log"), e.Data + Environment.NewLine); }
            catch (IOException) {}
        };
        proc.Exited += (s,e) => Post(() => {
            if (child == proc) { child=null; Emit(new {type="stopped"}); }
            proc.Dispose();
        });
        proc.Start();
        proc.StandardInput.AutoFlush = true;
        proc.BeginOutputReadLine(); proc.BeginErrorReadLine();
    }
}
