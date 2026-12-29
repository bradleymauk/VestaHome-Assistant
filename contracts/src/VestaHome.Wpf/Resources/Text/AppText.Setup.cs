namespace VestaHome.Wpf.Resources.Text;

public static partial class AppText
{
    #region Pinned to HA

    public const string SetupApiHeading = "Choose an API";
    public const string SetupCloud = "Cloud API";
    public const string SetupLocal = "Local API";
    public const string NotYetSupported = "not yet supported";
    public const string SetupDetailsHeading = "Local board details";
    public const string SetupBack = "back";
    public const string SetupNext = "next";
    public const string SetupDiscoverHelp = "Checks whether the Vestaboard can be reached at this address.";
    public const string SetupAddressHelp = "Wi-Fi: use the board's IP address. Ethernet: use its IP address or .local hostname. Find network details in the Vestaboard app's Advanced Settings. A successful check confirms connectivity, not the entered Board ID.";
    public const string SetupAuthenticationHeading = "Authenticate Local API";
    public const string SetupCredentialHelp = "Enter the emailed enablement token. If this board is already enabled, also enter its Local API key.";
    public const string SetupVerificationFailed = "Validation failed. The board and credentials were not saved\nCheck the connection and try again";
    public const string SetupBoardTypeMismatch = "This connection returned a 3 × 15 Note-compatible layout, but Flagship requires 6 × 22.\nCheck the board address and selected board type.";
    public const string ImportConfiguration = "import configuration";
    public const string ImportConfigurationFailed = "The configuration could not be imported. Check the file version, board details and connection, then try again.";
    public const string ImportDuplicateName = "A Vestaboard with this name already exists. Change its name in the configuration file before importing.";
    public const string ImportDuplicateEndpoint = "This Vestaboard address is already configured. Edit the existing board in Settings instead.";
    public const string SetupExistingKeyChoice = "I already have a Local API key";
    public const string SetupEmailedToken = "Emailed enablement token";
    public const string SetupRequestToken = "Request a Local API enablement token";
    public const string SetupActivate = "get local api key";
    public const string SetupValidateAndSave = "validate and save";
    public const string SetupKeyBackupWarning = "Save a backup before exiting if you need this key.";
    public const string SetupCopyKey = "Copy API key";
    public const string SetupSaveKey = "Save API key backup";
    public const string SetupKeyBackupAvailabilityHelp = "Enter both the emailed token and Local API key to enable key backup actions.";
    public const string SetupActivateHelp = "Complete the required token and Local API key fields to validate and save the board.";
    public const string SetupKeyCopied = "Copied to clipboard.";
    public const string SetupKeyCopyUnavailable = "The clipboard is unavailable. Try Copy again.";
    public const string SetupKeyExportFailed = "The backup could not be saved. The key is retained; choose Save to retry.";

    #endregion

    #region WPF only

    public const string SetupTitle = "Set up " + ApplicationName;
    public const string SetupCloudUnavailable = "Cloud API is not available yet.";
    public const string ConfiguredBoardNameExists = "Another configured board already uses this name. Choose a different name.";
    public const string BoardIdLabel = "Board ID";
    public const string BoardIdHelp = "In the Vestaboard app, open Settings, then Current Vestaboard.\nCopy the Board ID below the board name.";
    public const string ConfiguredBoardIdExists = "This Board ID is already configured. Edit the existing board to update its address.";
    public const string SetupDiscovering = "Checking the Vestaboard connection...";
    public const string SetupDiscovered = "The address is responding. Continue to authenticate the Vestaboard.";
    public const string BoardAddressResponding = "The address is responding. Saving will validate the connection.";
    public const string SetupNextHelp = "Continue to Local API authentication. No request is sent yet.";
    public const string SetupExistingKey = ApiKeyLabel;
    public const string SetupRequestTokenFailed = "The token request page could not be opened.";
    public static string FormatSetupLocation(string location) => $"Location: {location}";
    public const string SetupKeyRecovery = "A setup key is retained. Continue to verify without activating again.";
    public const string SetupEditDetailsHelp = "The key is retained. Correct these details, then choose Next to save and verify without activating again.";
    public const string SetupReplaceKeyHelp = "Enter a different existing API key. This does not repeat activation; the current checkpoint remains saved until you submit the replacement.";
    public const string SetupExitBlocked = "Setup is running or an obtained key has not been saved or backed up. Wait for the operation, retry settings save, or save a key backup before exiting.";
    public const string SetupDetailsInvalid = "Enter a name and location, each no longer than 100 characters.";
    public const string SetupCredentialInvalid = "Enter a token or key of at most 512 characters without line breaks.";
    public const string SetupApiKeyInvalid = "Enter the existing Local API key, no longer than 512 characters and without line breaks.";
    public const string SetupUnavailable = "Setup authentication is unavailable in this host.";
    public const string SetupAcquiring = "Obtaining and saving the Local API key…";
    public const string SetupVerifying = "Validating board access before saving…";
    public const string SetupCompleted = "Connection verified and board registered.";
    public const string SetupNoteName = "Vestaboard Note";
    public const string SetupWrongProduct = "The board returned a frame for a different product. Check the address and board type.";
    public const string SetupKeyReady = "Local API key obtained. Validate board communication and save the board settings.";
    public const string SetupCopyConfirmationFailed = "Copy confirmation could not be updated.";
    public const string SetupKeyExported = "API key backup saved. Keep the unencrypted file private.";
    public const string SetupKeyExportCancelled = "Backup cancelled. No file was saved.";
    public const string SetupExportDialogTitle = "Save API key backup (contains a secret)";
    public const string SetupExportTextFilter = "VestaHome configuration (*.vestahome)|*.vestahome";
    public const string ImportErrorClose = "close";
    public const string SetupLivingRoom = Windows.Settings.BoardConfiguration.DefaultLocation;
    public const string SetupKitchen = "Kitchen";
    public const string SetupOffice = "Office";
    public const string SetupStudio = "Studio";
    public const string SetupBasement = "Basement";
    public const string SetupBedroom = "Bedroom";
    public const string SetupBar = "Bar";

    #endregion
}
