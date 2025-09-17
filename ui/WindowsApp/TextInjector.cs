using System;
using System.Runtime.InteropServices;

namespace WindowsApp
{
    // Sends keystrokes to the currently focused window.
    // Uses Win32 SendInput with KEYEVENTF_UNICODE so it supports Persian characters.
    public class TextInjector
    {
        [StructLayout(LayoutKind.Sequential)]
        private struct INPUT
        {
            public uint type;
            public INPUTUNION U;
        }

        [StructLayout(LayoutKind.Explicit)]
        private struct INPUTUNION
        {
            [FieldOffset(0)] public KEYBDINPUT ki;
            // Mouse and hardware inputs omitted
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct KEYBDINPUT
        {
            public ushort wVk;
            public ushort wScan;
            public uint dwFlags;
            public uint time;
            public IntPtr dwExtraInfo;
        }

        private const uint INPUT_KEYBOARD = 1;
        private const uint KEYEVENTF_KEYUP = 0x0002;
        private const uint KEYEVENTF_UNICODE = 0x0004;
        private const ushort VK_BACK = 0x08;

        [DllImport("user32.dll", SetLastError = true)]
        private static extern uint SendInput(uint nInputs, INPUT[] pInputs, int cbSize);

        public void ApplyDelta(TypingDelta delta)
        {
            if (delta.DeleteCount > 0)
            {
                SendBackspaces(delta.DeleteCount);
            }

            if (!string.IsNullOrEmpty(delta.InsertText))
            {
                TypeText(delta.InsertText);
            }
        }

        public void TypeText(string text)
        {
            if (string.IsNullOrEmpty(text)) return;

            // For BMP characters (including Persian), send as UNICODE.
            // For surrogate pairs, this sends UTF-16 code units sequentially which is acceptable for SendInput.
            foreach (var ch in text)
            {
                SendUnicodeChar(ch);
            }
        }

        public void SendBackspaces(int count)
        {
            if (count <= 0) return;
            var inputs = new INPUT[count * 2]; // down+up per backspace
            int idx = 0;
            for (int i = 0; i < count; i++)
            {
                inputs[idx++] = MakeVkKey(VK_BACK, false);
                inputs[idx++] = MakeVkKey(VK_BACK, true);
            }
            var sent = SendInput((uint)inputs.Length, inputs, Marshal.SizeOf<INPUT>());
            if (sent != inputs.Length)
            {
                // Best-effort; in practice this can fail if no window is focused.
                // Consider logging if needed.
            }
        }

        private void SendUnicodeChar(char ch)
        {
            var inputs = new INPUT[2];
            inputs[0] = MakeUnicodeKey(ch, false);
            inputs[1] = MakeUnicodeKey(ch, true);

            var sent = SendInput((uint)inputs.Length, inputs, Marshal.SizeOf<INPUT>());
            if (sent != inputs.Length)
            {
                // Best-effort; ignore failure here to avoid throwing from UI thread.
            }
        }

        private static INPUT MakeUnicodeKey(char ch, bool keyUp)
        {
            return new INPUT
            {
                type = INPUT_KEYBOARD,
                U = new INPUTUNION
                {
                    ki = new KEYBDINPUT
                    {
                        wVk = 0, // must be 0 for KEYEVENTF_UNICODE
                        wScan = ch,
                        dwFlags = KEYEVENTF_UNICODE | (keyUp ? KEYEVENTF_KEYUP : 0),
                        time = 0,
                        dwExtraInfo = IntPtr.Zero
                    }
                }
            };
        }

        private static INPUT MakeVkKey(ushort vk, bool keyUp)
        {
            return new INPUT
            {
                type = INPUT_KEYBOARD,
                U = new INPUTUNION
                {
                    ki = new KEYBDINPUT
                    {
                        wVk = vk,
                        wScan = 0,
                        dwFlags = keyUp ? KEYEVENTF_KEYUP : 0,
                        time = 0,
                        dwExtraInfo = IntPtr.Zero
                    }
                }
            };
        }
    }
}