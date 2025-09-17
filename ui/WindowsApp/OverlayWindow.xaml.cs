using System;
using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;

namespace WindowsApp
{
    public partial class OverlayWindow : Window
    {
        private static readonly IntPtr HWND_TOPMOST = new IntPtr(-1);

        private const uint SWP_NOSIZE = 0x0001;
        private const uint SWP_NOMOVE = 0x0002;
        private const uint SWP_NOACTIVATE = 0x0010;
        private const uint SWP_SHOWWINDOW = 0x0040;

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SetWindowPos(
            IntPtr hWnd, IntPtr hWndInsertAfter,
            int X, int Y, int cx, int cy, uint uFlags);

        public OverlayWindow()
        {
            InitializeComponent();
        }

        // Show without activating and ensure it stays on top.
        public void ShowNonOwnedTopMost()
        {
            if (!IsVisible)
            {
                // ShowActivated is False in XAML; this won't steal focus.
                Show();
            }

            var helper = new WindowInteropHelper(this);
            _ = SetWindowPos(
                helper.Handle,
                HWND_TOPMOST,
                0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW
            );
        }

        // Optional helper to update the overlay preview text.
        public void SetPartialText(string text)
        {
            PartialText.Text = text;
        }
    }
}