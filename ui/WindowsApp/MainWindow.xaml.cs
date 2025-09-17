using System;
using System.Windows;
using System.Windows.Interop;
using Forms = System.Windows.Forms;
using System.Drawing;
using System.Threading;

namespace WindowsApp
{
    public partial class MainWindow : Window
    {
        private const int HOTKEY_ID = 9000;
        private HwndSource? _source;
        private Forms.NotifyIcon? _tray;
        private bool _dictationActive = false;
        private OverlayWindow? _overlay;

        private readonly TypingEngine _engine = new TypingEngine
        {
            ConvertLatinToPersianDigits = false,
            InsertRLMAtStart = true
        };
        private readonly TextInjector _injector = new TextInjector();

        private IBackendClient _backend = new DummyBackendClient();
        private CancellationTokenSource? _dictationCts;

        public MainWindow()
        {
            InitializeComponent();
            Loaded += OnLoaded;
            Closed += OnClosed;

            StartBtn.Click += (_, __) => StartDictation();
            StopBtn.Click += (_, __) => StopDictation();
            ShowOverlayBtn.Click += (_, __) => ToggleOverlay();
        }

        private void OnLoaded(object sender, RoutedEventArgs e)
        {
            _overlay = new OverlayWindow();
            InitTrayIcon();

            var helper = new WindowInteropHelper(this);
            _source = HwndSource.FromHwnd(helper.Handle);
            _source.AddHook(HwndHook);

            try
            {
                HotkeyManager.Register(helper.Handle, HOTKEY_ID, HotkeyManager.ModifierKeys.Control, System.Windows.Input.Key.D);
            }
            catch (Exception ex)
            {
                StatusText.Text = "Status: Hotkey unavailable (Ctrl+D)";
                _tray?.ShowBalloonTip(3000, "Hotkey Registration Failed", $"Ctrl+D unavailable: {ex.Message}", Forms.ToolTipIcon.Warning);
            }
        }

        private void OnClosed(object? sender, EventArgs e)
        {
            var helper = new WindowInteropHelper(this);
            HotkeyManager.Unregister(helper.Handle, HOTKEY_ID);
            _source?.RemoveHook(HwndHook);
            _tray?.Dispose();
            _overlay?.Close();
        }

        private IntPtr HwndHook(IntPtr hwnd, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
        {
            const int WM_HOTKEY = 0x0312;
            if (msg == WM_HOTKEY && wParam.ToInt32() == HOTKEY_ID)
            {
                ToggleDictation();
                handled = true;
            }
            return IntPtr.Zero;
        }

        private void ToggleDictation()
        {
            if (_dictationActive) StopDictation();
            else StartDictation();
        }

        private void StartDictation()
        {
            if (_dictationActive) return;
            _dictationActive = true;

            _engine.ResetPartial();

            _dictationCts?.Cancel();
            _dictationCts?.Dispose();
            _dictationCts = new CancellationTokenSource();
            var ct = _dictationCts.Token;

            // Subscribe to backend events
            _backend.PartialReceived += OnPartialTranscript;
            _backend.FinalReceived += OnFinalTranscript;
            _backend.EndOfUtterance += () => { /* optional: update UI or play sound */ };

            // Start backend (defaults for Persian)
            var options = new BackendStartOptions(
                Language: "fa",
                EnablePartials: true,
                MaxDelay: 1.5,
                DigitMode: DigitMode.Persian
            );
            _ = _backend.StartAsync(options, ct);

            StatusText.Text = "Status: Listening…";
            StartBtn.IsEnabled = false;
            StopBtn.IsEnabled = true;
            _overlay?.SetPartialText("Speak now");
            _overlay?.ShowNonOwnedTopMost();
        }

        private void StopDictation()
        {
            // Update state early to avoid race with incoming events
            _dictationActive = false;

            // Unsubscribe from backend events
            _backend.PartialReceived -= OnPartialTranscript;
            _backend.FinalReceived -= OnFinalTranscript;
            // EndOfUtterance was subscribed with a lambda; safe to leave as-is for dummy backend

            // Stop backend
            var cts = _dictationCts;
            _dictationCts = null;
            try { cts?.Cancel(); } catch { /* ignore */ }
            _ = _backend.StopAsync();

            _engine.ResetPartial();
            StatusText.Text = "Status: Idle";
            StartBtn.IsEnabled = true;
            StopBtn.IsEnabled = false;
            _overlay?.Hide();
        }

        private void ToggleOverlay()
        {
            if (_overlay == null) return;
            if (_overlay.IsVisible) _overlay.Hide();
            else _overlay.ShowNonOwnedTopMost();
        }

        private void InitTrayIcon()
        {
            _tray = new Forms.NotifyIcon();
            _tray.Icon = SystemIcons.Application;
            _tray.Text = "Windows Dictation Assistant";
            _tray.Visible = true;

            var menu = new Forms.ContextMenuStrip();
            var startItem = new Forms.ToolStripMenuItem("Start (Ctrl+D)");
            startItem.Click += (_, __) => StartDictation();
            var stopItem = new Forms.ToolStripMenuItem("Stop");
            stopItem.Click += (_, __) => StopDictation();
            var overlayItem = new Forms.ToolStripMenuItem("Toggle Overlay");
            overlayItem.Click += (_, __) => ToggleOverlay();
            var exitItem = new Forms.ToolStripMenuItem("Exit");
            exitItem.Click += (_, __) => System.Windows.Application.Current.Shutdown();

            menu.Items.Add(startItem);
            menu.Items.Add(stopItem);
            menu.Items.Add(new Forms.ToolStripSeparator());
            menu.Items.Add(overlayItem);
            menu.Items.Add(new Forms.ToolStripSeparator());
            menu.Items.Add(exitItem);

            _tray.ContextMenuStrip = menu;
            _tray.DoubleClick += (_, __) =>
            {
                if (this.WindowState == WindowState.Minimized) this.WindowState = WindowState.Normal;
                this.Show();
                this.Activate();
            };
        }

        // Backend wiring points:
        // Call these from the Speechmatics backend (via IPC) to type into the focused control.
        public void OnPartialTranscript(string text)
        {
            if (!_dictationActive) return;
            var delta = _engine.OnPartial(text ?? string.Empty);
            _injector.ApplyDelta(delta);
            _overlay?.SetPartialText(text ?? string.Empty);
        }

        public void OnFinalTranscript(string text)
        {
            if (!_dictationActive) return;
            var delta = _engine.OnFinal(text ?? string.Empty);
            _injector.ApplyDelta(delta);

            // Optional auto-space after an utterance for natural dictation flow
            _injector.TypeText(" ");
            _overlay?.SetPartialText(string.Empty);
        }
    }
}