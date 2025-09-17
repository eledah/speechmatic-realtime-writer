using System;
using System.Threading;
using System.Threading.Tasks;

namespace WindowsApp
{
    public enum DigitMode
    {
        Latin,
        Persian
    }

    public sealed record BackendStartOptions(
        string Language,
        bool EnablePartials,
        double MaxDelay,
        DigitMode DigitMode
    );

    public interface IBackendClient
    {
        event Action<string>? PartialReceived;
        event Action<string>? FinalReceived;
        event Action? EndOfUtterance;

        Task StartAsync(BackendStartOptions options, CancellationToken token);
        Task StopAsync();
    }

    // Placeholder client for wiring UI flow before the real backend is connected.
    // Replace with an IPC/WebSocket-backed implementation later.
    public sealed class DummyBackendClient : IBackendClient
    {
        public event Action<string>? PartialReceived;
        public event Action<string>? FinalReceived;
        public event Action? EndOfUtterance;

        private CancellationTokenSource? _internalCts;
        private Task? _runLoop;

        public Task StartAsync(BackendStartOptions options, CancellationToken token)
        {
            // Simulate a running session without producing transcripts.
            _internalCts = CancellationTokenSource.CreateLinkedTokenSource(token);
            var ct = _internalCts.Token;

            _runLoop = Task.Run(async () =>
            {
                // No-op loop, reserved for future simulation or health pings
                try
                {
                    while (!ct.IsCancellationRequested)
                    {
                        await Task.Delay(250, ct);
                    }
                }
                catch (OperationCanceledException) { /* expected */ }
            }, ct);

            return Task.CompletedTask;
        }

        public async Task StopAsync()
        {
            try
            {
                _internalCts?.Cancel();
                if (_runLoop != null)
                {
                    await Task.WhenAny(_runLoop, Task.Delay(500));
                }
            }
            catch
            {
                // swallow
            }
            finally
            {
                _internalCts?.Dispose();
                _internalCts = null;
                _runLoop = null;
            }
        }
    }
}