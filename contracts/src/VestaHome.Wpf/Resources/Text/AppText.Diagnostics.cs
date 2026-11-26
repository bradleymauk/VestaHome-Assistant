namespace VestaHome.Wpf.Resources.Text;

public static partial class AppText
{
    #region Pinned to HA

    public const string DiagnosticsHeading = "Diagnostics";
    public const string DiagnosticsRefresh = "refresh";

    #endregion

    #region WPF only

    public const string DiagnosticsLogOpened = "The diagnostic log was opened.";
    public const string DiagnosticsDescription =
        "Review the local diagnostic log and Library database size. Logs exclude credentials and private message content.";
    public const string DiagnosticsLibraryFileLabel = "Active library file";
    public const string DiagnosticsLibrarySizeUnavailable = "Local Library database size unavailable";
    public static string FormatDiagnosticsLibrarySize(long bytes) => $"Local Library database size: {FormatFileSize(bytes)}";
    public const string DiagnosticsLogPathLabel = "Active log file";
    public const string DiagnosticsDebugLogPathLabel = "Debug timing log file";
    public const string DiagnosticsEnableDebugLog = "Enable debug timing log";
    public const string DiagnosticsOpenFolder = "open log folder";
    public const string DiagnosticsLogNotCreated = "The log file has not been created yet.";

    private static string FormatFileSize(long bytes) => bytes switch
    {
        >= 1_000_000_000 => $"{bytes / 1_000_000_000m:N1} GB",
        >= 1_000_000 => $"{bytes / 1_000_000m:N1} MB",
        >= 1_000 => $"{bytes / 1_000m:N1} KB",
        1 => "1 byte",
        _ => $"{bytes:N0} bytes",
    };

    #endregion
}
