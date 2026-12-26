namespace VestaHome.Wpf.Resources.Text;

public static partial class AppText
{
    #region Pinned to HA

    public const string HomeAssistantRoomPickerNoFloor = "Rooms without a floor";

    public const string SettingsDescription =
        "Manage your Vestaboards and application preferences.";
    public const string SettingsApplication = "Application";
    public const string StartupBoard = "Set as startup default";
    public const string NoPhysicalVestaboards = "no physical Vestaboards configured yet";
    public const string NoCategories = "no categories";

    #endregion

    #region WPF only

    public const string BoardNameReviewMissing = "No result was found. Review the current name in Settings. Save again to acknowledge it without sending a change.";
    public const string BoardNameRecovered = "The earlier rename was confirmed. No new change was sent.";
    public const string BoardNameAcknowledged = "The current name was acknowledged. No change was sent.";
    public const string BoardNamePending = "Unconfirmed board rename";
    public const string BoardNameCheckAgain = "No result was found. Review the current name and check again to acknowledge it without sending a change.";
    public const string BoardNameInvalid = "Enter a board name of 1 to 100 characters on one line.";
    public const string SettingsAddBoardHelp = "Open Vestaboard setup to add a new Vestaboard.";
    public const string SettingsHeading = "Application settings";
    public const string SettingsHomeAssistant = HomeAssistantApplicationName;
    public const string SettingsHomeAssistantDescription = "Manage the connection to " + HomeAssistantApplicationName + ".";
    public const string BoardsSettingsDescription =
        "Edit this Vestaboard’s name, connection address, and preferences.";
    public const string ApplicationSettingsHeading = SettingsApplication;
    public const string ApplicationSettingsDescription = "Manage your name, startup, notifications, board refresh, and animation.";
    public const string BoardNotificationsLabel = "Subscribe to updates";
    public const string BoardMonitoringLabel = "Enable monitoring";
    public const string BoardMonitoringIndicator = "Monitoring";
    public const string BoardSubscriptionIndicator = "Subscribed";
    public const string BoardPreferenceIndicatorHelp = "Saved preference. Use Edit board to change monitoring and update subscriptions.";
    public const string PopOutMonitoringGloballyDisabled = "Enable board monitoring in Application settings to open this board's pop-out.";
    public const string PopOutMonitoringDisabled = "Enable monitoring for this board in Boards settings to open its pop-out.";
    public const string BoardNotificationsHelp =
        "Requires global Vestaboard monitoring, global toast notifications, and this Vestaboard's monitoring. Your subscription choice is retained while disabled. Publish confirmations and operation errors use the global toast setting.";
    public const string BoardFavoriteIndicatorHelp = "Favorite board — used as the startup default.";
    public const string BoardDefaultIndicator = "Default";
    public const string BoardIdentityPreviewHelp = "Vestaboard identity preview.";
    public const string EditBoard = "edit Vestaboard";
    public const string SaveBoard = "save Vestaboard";
    public const string ConnectedBoard = Connected;
    public const string SettingsSaveAutomatically = "changes save automatically";
    public const string BoardPollingEnabledLabel = "Enable board monitoring";
    public const string BoardPollingIntervalLabel = "Check every (minutes)";
    public const string BoardPollingIntervalHelp = "Checks configured boards whose monitoring is enabled, one at a time. Toast preferences do not change monitoring. Manual refresh and post-publish verification remain available when monitoring is off.";
    public const string DeleteBoard = "delete board";
    public const string DeleteBoardConfirmationTitle = "Delete this Vestaboard?";
    public const string BoardDeleted = "The Vestaboard was deleted.";
    public const string DeleteBoardConfirmationBody = "This removes its protected connection settings and schedules from VestaHome. Saved boards and History are retained.";
    public const string DeleteBoardScheduleBlocked = "Review changes to this board, its schedules and any pending publications or Rotations before deleting it.";
    public const string DeleteBoardChanged = "This board changed. Review it again before deleting it.";
    public const string DeleteBoardRecovery = "Restart VestaHome to verify the board removal. Publishing is paused until verification finishes.";
    public const string SettingsSaveFailedTitle = "Settings not saved";
    public const string SettingsSaveFailed = ApplicationName + " could not save your settings.";
    public const string AiModelSetupHeading = "AI Model Setup";
    public const string AiModelSetupDescription =
        ApplicationName + " does not include an API key. Keys, prompts, and generated content are excluded from diagnostics.";
    public const string AiProviderLabel = "1. Provider";
    public const string DiagnosticsClearHelp = "Empty the active application log. Archived logs are retained.";
    public const string OpenAiRequirementsHeading = "OpenAI key requirements";
    public const string OpenAiModelsPermission = "Models — Read";
    public const string OpenAiModelsPermissionHelp = "List available models: GET /v1/models.";
    public const string OpenAiRequestsPermission = "Model capabilities — Request";
    public const string OpenAiRequestsPermissionHelp = "Generate Vestaboard content using POST /v1/responses. Permit Responses requests on a restricted key.";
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
    public const string AiApiKeyLabel = "2. Paste your provider API key";
    public const string AiApiKeyHelp = "Stored encrypted for your Windows user.";
    public const string DiscoverAiModels = "discover models";
    public const string GetProviderApiKey = "get an API key";
    public const string SaveAiModelSetup = "save model setup";
    public const string SaveAiModelSetupHelp = "Enter an API key, discover an available model, and save this setup.";
    public const string AiProviderUnavailableHelp = "This provider is not available yet.";
    public const string AiModelConfigured = "A model and protected API key are configured.";
    public const string AiModelNotConfigured = "Complete the model and API key fields to enable live AI generation.";

    #endregion
}
