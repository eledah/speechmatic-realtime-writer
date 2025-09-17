using System;
using System.Runtime.InteropServices;
using System.Windows.Input;

namespace WindowsApp
{
    public static class HotkeyManager
    {
        [Flags]
        public enum ModifierKeys : uint
        {
            None = 0x0000,
            Alt = 0x0001,
            Control = 0x0002,
            Shift = 0x0004,
            Win = 0x0008
        }

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool RegisterHotKey(IntPtr hWnd, int id, uint fsModifiers, uint vk);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool UnregisterHotKey(IntPtr hWnd, int id);

        public static void Register(IntPtr hwnd, int id, ModifierKeys modifiers, Key key)
        {
            uint vk = (uint)KeyInterop.VirtualKeyFromKey(key);
            if (!RegisterHotKey(hwnd, id, (uint)modifiers, vk))
            {
                throw new InvalidOperationException($"Failed to register hotkey (id={id}). Win32Error={Marshal.GetLastWin32Error()}");
            }
        }

        public static void Unregister(IntPtr hwnd, int id)
        {
            // Best-effort; ignore result to avoid exceptions on shutdown
            UnregisterHotKey(hwnd, id);
        }
    }
}