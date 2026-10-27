using System.Diagnostics.CodeAnalysis;

namespace VestaHome.Wpf.Resources.Text;

[SuppressMessage(
    "Design",
    "CA1515:Consider making public types internal",
    Justification = "XAML references centralized application text through x:Static.")]
public static partial class AppText
{
    // HA imports a literal-only subset by file and symbol; keep those exports literal.
    // The legacy DeleteTitleCase export intentionally carries the approved lowercase copy.
    public const string DeleteTitleCase = "delete";
    public const string Color = "Color";
    public const string Location = "Location";
    public const string BoardType = "Board type";
    public const string CategoryName = "Category name";
    public const string Delete = DeleteTitleCase;
    public const string Clear = "clear";
    public const string Recurrence = "Recurrence";
    public const string Boards = "Boards";
    public const string SettingsVestaboards = "Vestaboards";
    public const string About = "About";
    public const string Diagnostics = "Diagnostics";
    public const string History = "History";
    public const string Settings = "Settings";
    public const string Playground = "Playground";
    public const string UseInPlaygroundTooltip = "Load this reviewed board into the playground.";
    public const string UseInPlayground = "use in playground";
    public const string Cancel = "cancel";
    public const string Category = "Category";
    public const string Save = "save";
    public const string Random = "random";
    public const string Solid = "solid";
    public const string SearchLabel = "Search";
    public const string ApplicationName = "VestaHome";
    public const string HomeAssistantApplicationName = "VestaHome Assistant";
    public const string MainWindowTitle = ApplicationName;
    public const string Minimize = "Minimize";
    public const string Close = "Close";
    public const string ProductVestaboard = "Vestaboard";
    public const string ProductFlagship = "Flagship";
    public const string WorkspaceColorLabel = "Board color";
    public const string WorkspaceBoardLabel = "Board";
    public const string ShowCurrentBoardLabel = "Current board (read-only)";
    public const string CurrentBoardNotLoaded = "Current board has not been refreshed yet.";
    public const string ProductNote = "Note";
    public const string ProductNoteArray = "Note Array";
    public const string ProductUnavailable = "Setup is not available yet.";
    public const string UsePlayground = "use playground";
    public const string TemplateDataLabel = "Template data (JSON object)";
    public const string HorizontalAlignmentLabel = "Horizontal alignment";
    public const string VerticalAlignmentLabel = "Vertical alignment";
    public const string AlignmentLabel = "Alignment";
    public const string AlignLeft = "Align left";
    public const string AlignCenter = "Align center";
    public const string AlignRight = "Align right";
    public const string AlignTop = "Align top";
    public const string AlignMiddle = "Align middle";
    public const string AlignBottom = "Align bottom";
    public const string UnsupportedCharactersLabel = "Unsupported characters";
    public const string PortableJsonLabel = "Portable logical message JSON";
    public const string ApplyPreview = "Apply preview";
    public const string ClearPlayground = "Clear";
    public const string VisualEditorHeading = "Visual bit editor";
    public const string SelectedBitValueLabel = "Selected bit value";
    public const string ApplyBitValue = "Apply bit value";
    public const string CopyBitValue = "Copy bit";
    public const string PasteBitValue = "Paste bit";
    public const string ClipboardUnavailable = "The Windows clipboard is currently unavailable.";
    public const string InvalidClipboardBitValue = "The clipboard does not contain a recognized logical bit value.";
    public const string PortableJsonHeading = "Portable logical JSON";
    public const string PopOutVisualization = "Pop out visualization";
    public const string VisualizationAlwaysOnTop = "Always on top";
    public const string VisualizationWindowTitle = ApplicationName + " visualization";
    public const string VisualizationSourceTooltip = "The source currently driving this visualization.";

    public static string FormatBitCopied(string value) => $"Copied {value} from the selected bit.";

    public static string FormatBitPasted(string value) => $"Pasted {value} into the selected bit.";

    public static string FormatBitsCopied(int count) => $"Copied {count} selected bits.";
    public static string FormatBitCut(string value) => $"Cut {value} from the selected bit.";
    public static string FormatBitsCut(int count) => $"Cut {count} selected bits.";

    public static string FormatBitsPasted(int count) => $"Pasted {count} bits at the selected position.";

    public const string SelectionPasteOverflow = "The copied selection does not fit from the selected position.";

    public static string FormatReplacementWarning(int count) =>
        $"Preview updated with {count} unsupported character replacement{(count == 1 ? string.Empty : "s")}.";

    public static string FormatSelectedBitPosition(int row, int column) => $"Selected: row {row}, column {column}";
    public const string SetUpBoard = "Set up a board";
    public const string BoardAppearanceLabel = "Board appearance";
    public const string BoardAppearanceHelp = "Choose the physical Black or White Vestaboard finish used by the Playground preview.";
    public const string Ready = "Ready";
    public const string ReadyTooltip = "The application shell is running.";
    public const string Offline = "Offline";
    public const string Connected = "Connected";
    public const string ConnectivityCurrentTooltip = "Connected";
    public const string ConnectivityOfflineTooltip = "Offline";
    public const string ConnectivityStaleTooltip = "Offline. Displaying the last known board state.";
    public const string ConnectivityPlaygroundTooltip = "Local playground. No physical board connection.";
    public const string ConnectivityErrorPrefix = "Connection needs attention. ";
    public const string ConnectivityErrorLabel = "Connection error";
    public const string Stale = "Stale";
    public static string FormatBoardNameAndLocation(string name, string location) =>
        string.IsNullOrWhiteSpace(location) ? name : $"{name} — {location}";
    public static string Version { get; } = typeof(AppText).Assembly.GetName().Version?.ToString(3) ?? "0.0.0";
    public const string BoardDraftSource = "Draft preview";
    public const string TrayTooltip = ApplicationName;
    public const string TrayOpen = "Open";
    public const string TrayOpenLog = "Open Log";
    public const string TrayExit = "Exit " + ApplicationName;

    public static string FormatAboutSupportBody(string version) =>
        $"Please describe the issue you are experiencing.\r\n\r\nApp version: {version}";
    public const string UnexpectedErrorTitle = ApplicationName + " error";
    public const string UnexpectedErrorMessage =
        ApplicationName + " encountered an unexpected problem. Diagnostic details were written to the application log.";
    public const string UnexpectedErrorWithoutLogMessage =
        ApplicationName + " encountered an unexpected problem and could not write diagnostic details.";

    public static string FormatDiagnosticsLogSize(long bytes) => $"Active log size: {bytes:N0} bytes";
    public const string BoardSetupHeading = "Set up your Vestaboard";
    public const string BoardSetupDescription =
        "Name your board, choose its appearance, and enable the Local API with your emailed token. You can also save an existing API key.";
    public const string LocalApiAddressLabel = "Vestaboard Local API address";
    public const string LocalApiAddressHelp =
        "The default is http://vestaboard.local:7000. A board IP address or numbered mDNS name can also be used.";
    public const string BoardSelectorLabel = "Configured board";
    public const string AddBoard = "add board";
    public const string DefaultBoardName = "My Vestaboard";
    public const string BoardNameLabel = "Board name";
    public const string ProviderKindLabel = "API type";
    public const string SyncGroupLabel = "Synchronization group (optional)";
    public const string SyncGroupHelp = "Boards with the same group can be targeted together when synchronized sending is implemented.";
    public const string NewBoardReady = "Enter the new board details, then authenticate or save an existing key.";
    public const string BoardProviderNotAvailable = "That board and API combination is planned but is not implemented yet.";
    public const string TestConnection = "test connection";
    public const string CurrentBoardLabel = "Current board state";
    public const string TransitionEnabledLabel = "Use transition";
    public const string TransitionStrategyLabel = "Transition";
    public const string TransitionTypeLabel = "Type";
    public const string TransitionsHeading = "Transitions";
    public const string PreviewTransition = "Preview transition";
    public const string PreviewTransitionTooltip = "Preview transition in the playground";
    public const string StopTransitionPreview = "Stop / reset";
    public const string TransitionTimingHeading = "Optional timing";
    public const string TransitionIntervalLabel = "Step delay (ms)";
    public const string TransitionIntervalTooltip =
        "Time the physical board waits between transition steps. Use Device default to let the board choose the timing; a larger value makes the transition slower.";
    public const string TransitionStepSizeLabel = "Step size";
    public const string TransitionStepSizeTooltip =
        "Number of rows, columns, diagonals, or individual bits the physical board advances in each transition step. A larger value changes more of the board at once.";
    public const string TransitionDeviceDefault = "device default";
    public const string TransitionClassic = "Classic";
    public const string TransitionClassicDescription = "Clear all at once, then build the new characters.";
    public const string TransitionWave = "Wave";
    public const string TransitionWaveDescription = "Smooth left-to-right, one step at a time.";
    public const string TransitionDrift = "Drift";
    public const string TransitionDriftDescription = "Smooth right-to-left, one step at a time.";
    public const string TransitionCurtain = "Curtain";
    public const string TransitionCurtainDescription = "Smooth outside-in as columns meet at the center.";
    public const string TransitionRow = "Rows";
    public const string TransitionRowDescription = "Reveal the message one row step at a time.";
    public const string TransitionDiagonal = "Diagonal";
    public const string TransitionDiagonalDescription = "Reveal the message diagonally.";
    public const string TransitionRandomDescription = "Reveal bits in a randomized order.";
    public const string InitialSetupRequired = "Set up your first board to continue.";

    public static string FormatBoardMessage(string boardName, object deviceType, object providerKind, string message) =>
        $"{boardName} ({deviceType} / {providerKind}): {message}";
    public const string ApiKeyLabel = "Local API key";
    public const string ApiKeyHelp =
        "Stored encrypted for your Windows account inside the application settings file. You may also enter an existing key manually.";
    public const string ToastNotificationsLabel = "Enable toast notifications";
    public const string RunAtStartupLabel = "Start " + ApplicationName + " with Windows";
    public const string ToastDurationLabel = "Toast duration (1–30s)";
    public const string UseFlapAnimationLabel = "Use physical flap animation for previews";
    public const string FlapAnimationSpeedLabel = "Flap animation speed (1–5)";
    public const string SaveSettings = "save settings";
    public const string TestToast = "test toast";
    public const string TestToastTitle = ApplicationName + " notification";
    public const string TestToastMessage = "Toast notifications are configured and working.";
}
