using System;
using System.Text;

namespace WindowsApp
{
    public readonly record struct TypingDelta(int DeleteCount, string InsertText);

    // Computes incremental typing deltas between successive partials/finals.
    // Algorithm:
    // - Maintain previous partial text.
    // - For a new partial, compute LCP with previous.
    //   - Delete tail of previous (backspaces), insert new suffix.
    // - For a final, same delta then reset the previous buffer.
    public class TypingEngine
    {
        private string _prevPartial = string.Empty;

        // If true, converts ASCII digits 0-9 to Persian digits ۰-۹ before typing.
        public bool ConvertLatinToPersianDigits { get; set; } = false;

        // If true, prepends a Right-to-Left Mark U+200F at the start of the first segment.
        public bool InsertRLMAtStart { get; set; } = false;

        private const char RLM = '\u200F';

        public void ResetPartial()
        {
            _prevPartial = string.Empty;
        }

        // Called for each partial transcript update.
        public TypingDelta OnPartial(string partial)
        {
            string processed = Process(partial, isFirst: _prevPartial.Length == 0);
            int lcp = LongestCommonPrefix(_prevPartial, processed);
            int deleteCount = _prevPartial.Length - lcp;
            string insert = processed.Substring(lcp);

            _prevPartial = processed;
            return new TypingDelta(deleteCount, insert);
        }

        // Called when a final transcript arrives. Resets after committing.
        public TypingDelta OnFinal(string finalText)
        {
            string processed = Process(finalText, isFirst: _prevPartial.Length == 0);
            int lcp = LongestCommonPrefix(_prevPartial, processed);
            int deleteCount = _prevPartial.Length - lcp;
            string insert = processed.Substring(lcp);

            // Finalize segment and reset for next utterance
            _prevPartial = string.Empty;
            return new TypingDelta(deleteCount, insert);
        }

        private string Process(string input, bool isFirst)
        {
            input ??= string.Empty;

            if (ConvertLatinToPersianDigits)
            {
                input = ConvertDigitsToPersian(input);
            }

            if (InsertRLMAtStart && isFirst && input.Length > 0 && input[0] != RLM)
            {
                input = RLM + input;
            }

            return input;
        }

        private static int LongestCommonPrefix(string a, string b)
        {
            int len = Math.Min(a.Length, b.Length);
            int i = 0;
            while (i < len && a[i] == b[i]) i++;
            return i;
        }

        public static string ConvertDigitsToPersian(string s)
        {
            if (string.IsNullOrEmpty(s)) return s ?? string.Empty;
            var sb = new StringBuilder(s.Length);
            foreach (var ch in s)
            {
                if (ch >= '0' && ch <= '9')
                {
                    sb.Append((char)('\u06F0' + (ch - '0'))); // U+06F0..U+06F9
                }
                else
                {
                    sb.Append(ch);
                }
            }
            return sb.ToString();
        }
    }
}