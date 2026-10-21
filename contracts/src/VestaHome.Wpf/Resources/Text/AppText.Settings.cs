namespace VestaHome.Wpf.Resources.Text;

public static partial class AppText
{
    public const string SettingsAddBoardHelp = "Open board setup to add a new board.";
    public const string SettingsHeading = "Application settings";
    public const string SettingsDescription =
        "Manage your boards and application preferences.";
    public const string SettingsApplication = "Application";
    public const string BoardsSettingsDescription =
        "Edit board identity and preferences. Connection addresses and credentials remain protected in board setup.";
    public const string ApplicationSettingsHeading = SettingsApplication;
    public const string ApplicationSettingsDescription = "Choose how " + ApplicationName + " starts, notifies you, and provides diagnostics. Changes save automatically.";
    public const string BoardNotificationsLabel = "Subscribe to updates (toasts)";
    public const string BoardMonitoringLabel = "Enable monitoring for this board";
    public const string BoardMonitoringIndicator = "Monitoring";
    public const string BoardSubscriptionIndicator = "Subscribed";
    public const string BoardPreferenceIndicatorHelp = "Saved preference. Use Edit board to change monitoring and update subscriptions.";
    public const string PopOutMonitoringGloballyDisabled = "Enable board monitoring in Application settings to open this board's pop-out.";
    public const string PopOutMonitoringDisabled = "Enable monitoring for this board in Boards settings to open its pop-out.";
    public const string BoardNotificationsHelp =
        "Requires global board monitoring, global toast notifications, and this board's monitoring. Your subscription choice is retained while disabled. Publish confirmations and operation errors use the global toast setting.";
    public const string StartupBoardLabel = "Use as startup default";
    public const string StartupBoard = "Set as startup default";
    public const string StartupBoardSelected = "Startup default";
    public const string BoardFavoriteIndicatorHelp = "Favorite board — used as the startup default.";
    public const string BoardDefaultIndicator = "Default";
    public const string BoardIdentityPreviewHelp = "Board identity preview.";
    public const string EditBoard = "Edit board";
    public const string ConnectedBoard = "Connected";
#if LOCAL_SIMULATION
    public const string CreateSampleBoards = "Create sample boards";
    public const string CreateSampleBoardsHelp = "Creates three local, credential-free sample boards before a real board is configured.";
#endif
    public const string SettingsSaveAutomatically = "Changes save automatically.";
    public const string BoardPollingEnabledLabel = "Enable board monitoring";
    public const string BoardPollingIntervalLabel = "Check every (minutes)";
    public const string BoardPollingIntervalHelp = "Checks configured boards whose monitoring is enabled, one at a time. Toast preferences do not change monitoring. Manual refresh and post-publish verification remain available when monitoring is off.";
    public const string DeleteBoard = "Delete board";
    public const string DeleteBoardConfirmationTitle = "Delete this board?";
    public const string BoardDeleted = "The board was deleted.";
    public const string AdvancedDiagnostics = "Advanced diagnostics";
    public const string AdvancedDiagnosticsDescription = "Review the local diagnostic status and log folder.";
    public static string FormatDeleteBoardConfirmation(string boardName) =>
        $"Delete {boardName}? Its protected connection settings will be removed from this computer.";
    public const string SettingsSaveFailedTitle = "Settings not saved";
    public const string SettingsSaveFailed = ApplicationName + " could not save your settings.";
    public const string AiModelSetupHeading = "AI Model Setup";
    public const string OpenAiModelSetup = "set up or change AI model";
    public const string AiModelSetupDescription =
        ApplicationName + " does not include an API key. Add your provider key once; prompts are sent only when you choose generate, and keys, prompts, and generated content are excluded from normal diagnostics.";
    public const string AiProviderLabel = "1. Provider";
    public const string DiagnosticsClearHelp = "Empty the active application log. Archived logs are retained.";
    public const string DiagnosticsCleared = "Active log cleared.";
    public const string OpenAiRequirementsHeading = "OpenAI key requirements";
    public const string OpenAiModelsPermission = "Models — Read";
    public const string OpenAiModelsPermissionHelp = "List available models: GET /v1/models.";
    public const string OpenAiRequestsPermission = "Model capabilities — Request";
    public const string OpenAiRequestsPermissionHelp = "Generate board content using POST /v1/responses. Permit Responses requests on a restricted key.";
    public const string OpenAiProjectPermission = "Matching project access";
    public const string OpenAiProjectPermissionHelp = "The key and its owner's project role must allow these operations.";
    public const string OpenAiModelAccess = "Selected model access";
    public const string OpenAiModelAccessHelp = "The project/key must be allowed to use your chosen Responses-compatible model.";
    public const string OpenAiUnneededPermissions = "No organization-admin, file-upload, fine-tuning, or key-management permissions are needed for board generation.";
    public const string OpenAiProviderName = "OpenAI";
    public const string OpenAiProviderAutomationName = "OpenAI provider";
    public const string ClaudeProviderName = "Claude";
    public const string ClaudeProviderUnavailableAutomationName = "Claude provider, not yet available";
    public const string AiModelLabel = "3. Choose a default model";
    public const string AiModelHelp = "Discover models available to this key, then choose a compatible model.";
    public const string AiApiKeyLabel = "2. Paste your provider API key";
    public const string AiApiKeyHelp = "Use a project key with Models Read and Responses Request permissions. It is stored encrypted for your Windows user and is never sent to Vestaboard or written to logs.";
    public const string DiscoverAiModels = "discover models";
    public const string GetProviderApiKey = "get an API key";
    public const string SaveAiModelSetup = "save model setup";
    public const string SaveAiModelSetupHelp = "Enter an API key, discover an available model, and save this setup.";
    public const string AiProviderUnavailableHelp = "This provider is not available yet.";
    public const string AiModelConfigured = "A model and protected API key are configured.";
    public const string AiModelNotConfigured = "Complete the model and API key fields to enable live AI generation.";
}
