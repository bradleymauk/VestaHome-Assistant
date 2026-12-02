namespace VestaHome.Wpf.Resources.Text;

public static partial class AppText
{
    #region Pinned to HA

    public const string AdvancedEditorHorizontal = "Horizontal";
    public const string AdvancedEditorVertical = "Vertical";
    public const string AdvancedEditorUnsupported = "Unsupported characters";
    public const string AdvancedEditorSourceTooLarge = "Source is too large. Reduce it to 131,072 characters or fewer.";
    public const string AdvancedEditorFormat = "Format";
    public const string AdvancedEditorFormatTooltip = "Indent valid JSON with line breaks for readability. Available for JSON-based source modes.";
    public const string AdvancedEditorCompact = "Compact";
    public const string AdvancedEditorCompactTooltip = "Remove unnecessary JSON whitespace without changing its values. Available for JSON-based source modes.";
    public const string AdvancedEditorRepair = "Repair";
    public const string AdvancedEditorRepairTooltip = "Repair JSON comments or trailing commas, then format the result. Other syntax errors are left unchanged.";
    public const string AdvancedEditorUndo = "Undo";
    public const string AdvancedEditorUndoTooltip = "Undo the most recent source edit.";
    public const string AdvancedEditorRedo = "Redo";
    public const string AdvancedEditorRedoTooltip = "Redo the most recently undone source edit.";
    public const string AdvancedEditorValidate = "Validate";
    public const string AdvancedEditorValidateTooltip = "Compile the current source again and refresh its board preview.";
    public const string AdvancedEditorReadyToValidate = "Changes need validation.";
    public const string AdvancedEditorEmptyVbml = "Enter VBML or choose a template to preview.";
    public const string LibraryCategoryNameExists = "Category already exists";
    public const string SavedMessagesHeading = "Saved";
    public const string NoSavedBoards = "no saved boards";
    public const string DeleteSelectedHistoryEntries = "Delete selected History entries";
    public const string PermanentlyDeleteSelectedBoards = "Permanently delete selected boards";

    public const string CopyLive = "Copy Live";
    public const string CopyLiveHelp = "Copy the current Live board to Playground";
    public const string LiveBoardHeading = "Live board";
    public const string GraphicButton = "Library";
    public const string ClearPlaygroundTooltip = "Clear the playground board";
    public const string OpenLibraryTooltip = "Open the library";
    public const string OpenManage = "Open schedules and history";
    public const string HistoryLoading = "Loading History…";
    public const string ScheduleLoading = "Loading Schedule…";
    public const string ScheduleHeading = "Schedule";
    public const string ViewCalendars = "view calendars";
    public const string PublishHeading = "Publish";
    public const string PublishNow = "Publish";
    public const string PublishNowOption = "now";
    public const string PublishScheduledOption = "schedule";
    public const string PublishActionTooltip = "Publish the current Playground preview to {0}";
    public const string ScheduleActionTooltip = "Schedule the current Playground preview to {0}";
    public const string RecurrenceTooltip = "Frequency";
    public const string ScheduleReschedule = "reschedule";
    public const string LibraryGraphicsTab = "Boards";
    public const string LibraryTemplatesTab = "Templates";
    public const string SaveMessageNamePlaceholder = "Name";
    public const string SaveBoardHeading = "Save board";
    public const string LibraryPreviewLabel = "preview";
    public const string Overwrite = "overwrite";
    public const string OverwriteRecoveryHelp = "The previous contents will be kept in Deleted\nThe existing category and position will stay unchanged.";
    public const string LibraryCategoriesHeading = "Categories";
    public const string LibraryNewCategoryDropHelp = "Click to create a category, or drop a board here to create a category and move it there.";
    public const string LibraryCategoryAddHelp = "Create a new Library category.";
    public const string LibraryCategoryEdit = "edit";
    public const string LibraryCategoryDragHelp = "Drag to reorder category";
    public const string AddLibraryCategory = "add category";
    public const string AddLibraryCategoryHeading = "Add Library category";
    public const string DeletedHeading = "Deleted";
    public const string RestoreMessage = "restore";
    public const string RestoreAllBundled = "restore all bundled";
    public const string RestoreSelectedDeletedItems = "restore";
    public const string NoScheduledMessages = "no scheduled publishes";
    public const string NoTemplatesAvailable = "no templates are available";
    public const string DeleteSavedMessages = "Delete saved boards";
    public const string CancelPublish = "cancel publish";
    public const string KeepPublish = "keep publish";
    public const string CancelPublishConfirmationTitle = "Cancel publish?";
    public const string CancelSinglePublishConfirmation = "Cancel the 1 selected publish?";
    public const string PermanentlyDeleteItem = "Permanently delete board";
    public const string NoHistoryMessages = "no board publishes yet";
    public const string ApplyGraphicTooltip = "Select a board to load it into the playground.";
    public const string DeleteGraphicTooltip = "Move this board to Deleted.";
    public const string DeleteTemplateTooltip = "Move this template to Deleted.";
    public const string UseTemplateTooltip = "Select a template to load it into the playground.";
    public const string GraphicRandomColorsTooltip = "Use a random mix of the selected colors.";
    public const string GraphicSolidColorsTooltip = "Use one selected color.";
    public const string GraphicDensityTooltip = "Adjust how many board positions the board fills.";
    public const string LoadSavedMessageTooltip = "Load this saved board into the playground.";
    public const string GraphicColorMode = "Colors";
    public const string GraphicDensity = "Density";
    public const string PreviousCarouselItem = "previous";
    public const string NextCarouselItem = "next";
    public const string ColorWhite = "White";
    public const string ColorBlack = "Black";
    public const string PlaygroundGuideTitle = "Playground guide";
    public const string PlaygroundGuideKeyboardHeading = "Keyboard Map";
    public const string PlaygroundGuideBitColumn = "Bit";
    public const string PlaygroundGuideKeyColumn = "Key / Shortcut";
    public const string PlaygroundGuideKeyboardBody = "Select a bit or range, then type. Letters, numbers, supported punctuation, and Space (blank) are entered directly. Backspace blanks the previous bit; Delete blanks the selection.";
    public const string PlaygroundGuideClipboardHeading = "Copy and paste";
    public const string PlaygroundGuideClipboardBody = "Ctrl+C copies the selected rectangular bit range in Vestaboard format.\n\nCtrl+X copies it and blanks the selection.\n\nCtrl+V pastes a copied range at the selected bit; a single copied bit fills the whole current selection.\n\nPasted ranges must fit on the board.";
    public const string PlaygroundGuideSelectionHeading = "Mouse and keyboard selection";
    public const string PlaygroundGuideSelectionBody = "Click a bit to select it.\n\nDrag across bits to select a rectangular range.\n\nShift-click extends the rectangular selection.\n\nAn Arrow key collapses the range and moves one bit from the first selected bit.\n\nShift+Arrow extends the range from its active endpoint.\n\nRight-click a selected bit to choose a value for the complete selection.";
    public const string PlaygroundGuideHistoryHeading = "Edit history";

    public const string ScheduleEdit = "edit schedule";
    public const string SharedScheduleTarget = "Board";
    public const string ScheduleDateAndTime = "Date and time";
    public const string SharedSchedulePrivate = "Private";
    public const string PrivateSchedulePlaceholder = "Private scheduled message";
    public const string ConnectedScheduleBoard = "Shared board";
    public const string ConnectedScheduleRedacted = "Private · timing only; content is unavailable";
    public const string OwnedLibraryPurge = "delete permanently";
    public const string DeleteManageItemsConfirmationTitle = "Delete permanently?";
    public const string GraphicColorField = "Color Field";
    public const string GraphicBirthdayCandle = "Candle";
    public const string GraphicBirthdayCake = "Cake";
    public const string GraphicBirthdayBalloons = "Balloons";
    public const string GraphicSportsScoreboard = "Scoreboard";
    public const string GraphicSportsPennant = "Pennant";
    public const string GraphicSportsFootballField = "Football field";
    public const string GraphicMusicGuitar = "Guitar";
    public const string GraphicHolidayTree = "Tree";
    public const string GraphicHolidayHeart = "Heart";
    public const string GraphicHolidayFireworks = "Fireworks";
    public const string GraphicHolidayUnitedStatesFlag = "U.S. flag";
    public const string GraphicHolidayTurkey = "Turkey";
    public const string GraphicHolidayPumpkin = "Pumpkin";
    public const string GraphicHolidayWitchHat = "Witch hat";
    public const string GraphicHolidayBlackCat = "Black cat";
    public const string GraphicHolidayEaster = "Easter";
    public const string GraphicHolidayValentinesDay = "Valentine’s Day";
    public const string GraphicWeatherSunny = "Sunny";
    public const string GraphicWeatherPartlyCloudy = "Partly cloudy";
    public const string GraphicWeatherCloudy = "Cloudy";
    public const string GraphicWeatherRain = "Rain";
    public const string GraphicWeatherThunderstorm = "Thunderstorm";
    public const string GraphicWeatherSnow = "Snow";
    public const string GraphicWeatherWindy = "Windy";
    public const string GraphicFoodCoffee = "Coffee";
    public const string GraphicFoodWine = "Wine";
    public const string GraphicFoodBeer = "Beer";
    public const string GraphicFoodMargarita = "Margarita";
    public const string GraphicFoodCheeseburger = "Cheeseburger";
    public const string GraphicCategoryColor = "Color";
    public const string GraphicCategoryBirthday = "Birthday";
    public const string GraphicCategorySports = "Sports";
    public const string GraphicCategoryMusic = "Music";
    public const string GraphicCategoryHolidays = "Holidays";
    public const string GraphicCategoryWeather = "Weather";
    public const string GraphicCategoryFood = "Food";

    #endregion

    #region WPF only

    public const string DeletedBulkPurgeButton = "delete permanently";
    public const string SavedUseInEditor = "use in editor";
    public const string DeleteSavedSelectionTitle = "Delete saved items?";
    public static string FormatMoveSavedSelectionToDeleted(int count, bool rotations) => rotations
        ? $"Move the {count} selected rotations to Deleted?"
        : FormatDeleteSavedMessagesConfirmation(count);

    public const string LibraryCategoryWaitForRefresh = "Wait for the Library to finish updating before adding the category.";

    public const string CopyLiveApplied = "Live board copied to Playground. Nothing published.";
    public const string AllLibraryCategories = "All categories";
    public const string LibraryCategoryResize = "Drag left or right to resize categories";
    public const string PlaygroundHeading = ApplicationName + " playground";
    public const string PlaygroundInitialDraft = "VESTAHOME PLAYGROUND";
    public const string PlaygroundBoardLabel = "Editable Vestaboard preview";
    public const string NoBoardConfigured = "No board configured";
    public const string NoBoardConnected = "No board connected";
    public const string BoardNotConfigured = "Board not configured";
    public const string PlaygroundPreviewReady = "Preview updated locally.";
    public const string PlaygroundCleared = "Draft and preview cleared.";
    public const string PlaygroundVisualEditApplied = "The selected preview bit was updated locally.";
    public const string PlaygroundUndoApplied = "Undid the last board edit.";
    public const string PlaygroundRedoApplied = "Restored the last undone board edit.";
    public const string PlaygroundVisualizationSource = "Playground preview";
    public const string AdvancedEditorButton = "Advanced";
    public const string AdvancedEditorText = "Text";
    public const string AdvancedEditorVbml = "VBML";
    public const string AdvancedEditorTemplate = "Template";
    public const string AdvancedEditorLogicalJson = "Logical JSON";
    public const string AdvancedEditorSource = "Source";
    public const string AdvancedEditorSourceAutomationName = "Advanced editor source";
    public const string AdvancedEditorOfficialTemplate = "Official template";
    public const string AdvancedEditorTemplateData = "Template data";
    public const string AdvancedEditorPreview = "Preview";
    public const string AdvancedEditorUseTooltip = "Resolve source validation errors before using this board in the playground.";
    public const string AdvancedEditorLocalNotice = "Advanced edits remain local until applied.";
    public const string AdvancedEditorPlaygroundChanged = "The Playground changed. Reopen Advanced before applying this source.";
    public const string AdvancedEditorValid = "valid Flagship message · 6 rows × 22 columns · no unsupported values";
    public const string AdvancedEditorApplied = "Advanced composition applied to the playground.";
    public const string AdvancedEditorReferences = "Vestaboard references:";
    public const string AdvancedEditorVbmlReference = "VBML guide";
    public const string AdvancedEditorTemplateReference = "Template guide";
    public const string AdvancedEditorCharacterReference = "Characters";
    public const string AdvancedEditorApiReference = "Message format";
    public const string MessageLibraryHeading = ApplicationName + " library";
    public const string PublishNowOptionTooltip = "Publish the current playground immediately.";
    public const string PublishScheduledOptionTooltip = "Choose a date, time, and recurrence.";
    public const string PublishRequiresBoardTooltip = "Configure a board before publishing.";
    public const string ScheduleRequiresBoardTooltip = "Configure a board before scheduling.";
    public const string Schedule = ScheduleHeading;
    public const string PublishDate = "Publish date";
    public const string PublishTime = "Publish time";
    public const string PublishTimeInvalid = "Enter a valid time.";
    public const string PublishTimeMustBeFuture = "Choose a date and time in the future.";
    public const string ScheduleDaily = "Schedule Daily";
    public const string ScheduleWeekly = "Schedule Weekly";
    public const string ScheduleConflict = "Another active schedule already uses this board and time.";
    public const string ScheduleDelivered = "The scheduled board was published.";
    public const string SchedulePublishNow = "publish now";
    public const string StartupMissedScheduleAlertHeading = "Scheduled publish missed";
    public const string StartupMissedScheduleIgnore = "ignore";
    public const string StartupMissedScheduleReview = "go to schedule";
    public const string LibraryAiTab = "AI Composer";
    public const string LibraryIntegratedAiTab = "AI Composer- Integrated";
    public const string AiComposerHeading = "Compose a board";
    public const string AiComposerSetupHeading = "Set up AI Composer";
    public const string AiComposerSetupMessage =
        "AI Composer needs a provider model and your API key before it can generate boards.";
    public const string AiComposerSetupDisclaimer =
        "Your prompt is sent to the selected AI provider only when you choose generate. API keys are protected for your Windows user. Keys, prompts, and generated boards are excluded from normal diagnostics. Provider usage may incur charges under your account.";
    public const string AiComposerLaunchSetup = "set up AI Composer";
    public const string AiComposerEditSetup = "edit model setup";
    public const string AiComposerDeleteSetup = "delete model setup";
    public const string AiComposerProviderLabel = "Provider";
    public const string AiComposerModelLabel = "Model";
    public const string AiComposerSavedKeyReady = "Saved API key available. Access and quota are checked when you generate.";
    public const string AiComposerSavedModelHelp = "Discovered models, lowest cost first; access is not confirmed until used. Selecting a model saves it as the new default. Refresh the catalog in model setup.";
    public const string AiUnavailableSuffix = " (unavailable)";
    public const string AiComposerPreviewEmpty = "no board generated yet";
    public const string AiComposerAlternativesLabel = "Generated alternatives";
    public const string AiComposerNoAlternatives = "No alternatives yet";
    public static string FormatAiAlternativePosition(int position, int count) =>
        string.Format(System.Globalization.CultureInfo.CurrentCulture, "{0} of {1}", position, count);
    public const string AiComposerRevisionPreviewLabel = "Revision preview";
    public const string AiComposerDeleteSetupHelp = "Remove the saved AI provider, model and API key from this app. Boards and saved content are retained.";
    public const string AiComposerPreviousAlternative = "Previous generated alternative";
    public const string AiComposerNextAlternative = "Next generated alternative";
    public const string AiComposerPromptLabel = "Describe the board you want";
    public const string AiComposerPromptPlaceholder = "Example: Welcome the team to the fall kickoff";
    public const string AiComposerYou = "You";
    public const string AiComposerAssistant = LibraryAiTab;
    public const string AiComposerResetComposition = "Reset composition";
    public const string AiOrganizationVerification = "Organization verification is required for this model. Verify your organization in OpenAI settings; access may take up to 15 minutes to update.";
    public const string AiModelDiscoveryCaveat = "Discovered models are candidates, not confirmed access.";
    public const string AiRefreshAccess = "refresh access";
    public const string AiModelUnavailableHelp = "This model was rejected during this session. Resolve access or verification, then refresh access to retry.";
    public const string AiVerifyOrganization = "verify organization";
    public const string AiLiveDataGuidance = "Live weather and current-data tools are not connected. Paste verified forecast/data below, or choose a request that does not require live information. No request was sent.";
    public const string AiSuppliedDataLabel = "Verified forecast / current data (optional)";
    public const string AiCompositionStyleLabel = "Content";
    public const string AiCompositionScopeLabel = "Composition";
    public const string AiNewBoard = "New board";
    public const string AiRefineCurrent = "Refine current";
    public const string AiResponseTokenLabel = "4. Maximum response tokens";
    public const string AiResponseTokenReset = "reset";
    public static string AiResponseTokenHelp => string.Format(
        System.Globalization.CultureInfo.CurrentCulture,
        "Recommended: {0:N0} per attempt. Smaller limits may stop generation early; higher limits can increase cost and wait time. Provider limits still apply.",
        Windows.Settings.AiModelConfiguration.RecommendedResponseTokens);
    public const string AiComposerOutputLimit = "Generation reached its response token limit before completing a board. Try a simpler request or another model.";
    public const string AiComposerIncompleteResponse = "The provider stopped before completing a board. No partial board was applied.";
#if LOCAL_SIMULATION
    public const string AiDebugHeading = "Debug request / response — includes prompt content";
    public const string AiDebugCopy = "copy request and response";
#endif
    public const string AiComposerAddProvider = "add provider";
    public const string AiComposerGeneratedSummary = "Generated {0} option(s). Selected: {1}.";
    public const string AiComposerGenerate = "generate";
    public const string AiGenerateActionHelp = "Generate board options from this prompt using the selected AI model.";
    public const string AiGenerateSetupHelp = "Set up an AI provider and model before generating.";
    public const string AiGeneratePromptHelp = "Enter a prompt before generating.";
    public const string AiGenerateBusyHelp = "Generation is already in progress.";
    public const string AiComposerCancelHelp = "Cancel the active generation request.";
    public const string AiComposerIdleDescription =
        "Describe your board, then generate and review the preview.";
    public const string AiComposerGenerating = "Generating a board preview...";
    public const string AiComposerCancelled = "Generation cancelled.";
    public const string AiComposerNoResults = "The provider returned no usable board previews.";
    public const string AiComposerReviewResult = "Review the result, then choose " + UseInPlayground + ".";
    public const string AiComposerRevisionLabel = "Revision history";
    public const string AiComposerRevertRevision = "revert";
    public const string AiComposerNoUsage = "Provider usage was not reported.";
    public static string FormatAiUsage(int input, int output, int total) => string.Format(
        System.Globalization.CultureInfo.CurrentCulture, "Last response: {0:N0} input · {1:N0} output · {2:N0} total tokens", input, output, total);
    public const string AiComposerReverted = "Reverted to revision {0}.";
    public const string AiComposerGenerationFailed = "The board could not be generated.";
    public const string AiComposerApplied = "AI composition applied to the playground.";
    public const string AiComposerAssistedHeading = "Create with an AI chat";
    public const string AiComposerAssistedDescription =
        "Describe the board, copy the generated prompt into any AI chat, then paste its response here. Everything is validated locally before a preview is created.";
    public const string AiComposerAssistedDisclaimer =
        "External chatbots may ignore instructions, return invalid board data, or omit the requested image without explanation. Review their response carefully; this app validates the pasted JSON but cannot control the chatbot's output.";
    public const string AiComposerEditPromptTemplate = "edit prompt template";
    public const string AiComposerPromptTemplateHeading = "Edit prompt template at your own risk";
    public const string AiComposerPromptTemplateHelp =
        "Keep {{REQUEST}}, {{VALUES}}, and {{APPEARANCE}} in the template. Changes are stored for your Windows user and may affect response quality.";
    public const string AiComposerSavePromptTemplate = "save template";
    public const string AiComposerSavePromptTemplateDisabledTooltip =
        "Keep {{REQUEST}}, {{VALUES}}, and {{APPEARANCE}} in their labeled sections before saving.";
    public const string AiComposerRestorePromptTemplate = "restore bundled master";
    public const string AiComposerPromptTemplateSaved = "Prompt template saved.";
    public const string AiComposerPromptTemplateRestored = "Bundled prompt template restored.";
    public const string AiComposerPromptTemplateFailed = "The prompt template could not be read or saved.";
    public const string AiComposerPromptTemplateValidationHeading = "Prompt template needs attention";
    public const string AiComposerAssistedRequestLabel = "What should the board show?";
    public const string AiComposerCreatePrompt = "generate prompt";
    public const string AiComposerCreatePromptTooltip = "Describe the board to enable prompt generation.";
    public const string AiComposerExternalResponseLabel = "Response from the AI chat";
    public const string AiComposerCreatePreview = "create board preview";
    public const string AiComposerCreatePreviewTooltip = "Paste a complete chatbot response to create a board preview.";
    public const string AiComposerPromptCopied = "Prompt copied. Paste it into an AI chat, then copy the complete response.";
    public const string AiComposerResponseImported = "The response is valid. Review the board before using it in the playground.";
    public const string AiComposerClipboardFailed = "The clipboard is unavailable. Copy or paste the text manually.";
    public const string AiComposerResponseMissingJson = "The response does not contain a JSON object.";
    public const string AiComposerImportedBoard = "Imported board";
    public const string SaveMessageNameLabel = "Save current board as";
    public const string SaveCurrentBoardHelp = "Save the current board to the selected category.";
    public const string SaveMessageNameRequired = "Enter a board name of 1–80 characters.";
    public const string ProtectedLibraryBoardName = "This built-in board name is protected, including while deleted";
    public const string SaveMessageNameExists = "A saved board with this name already exists";
    public const string SaveMessageRenameCollision = "This name is already used by another saved board";
    public const string SaveMessageAmbiguousCollision = "More than one existing board of this type has this name. Rename those items in Library before saving; nothing was overwritten.";
    public const string SaveMessageCollisionChanged = "The existing board changed. Save again to review the current match; nothing was overwritten.";
    public const string OverwriteExistingBoardHeading = "Overwrite existing board";
    public const string BundledOverwriteRecoveryHelp = "Your board will replace this board in its category. The bundled original stays in Deleted. Restoring it keeps your saved replacement active under a unique revised name.";
    public const string RestoreOriginalHeading = "Restore bundled original?";
    public const string RestoreOriginalAction = "restore original";
    public const string RestoreSelectedBoardsHeading = "Restore deleted boards?";
    public const string RestoreSelectedBoardsHelp = "Restore the selected boards in one action. Bundled originals return with their bundled names. Active replacements stay in Saved as name - revised, with a sequence number if needed; their contents, category and position are unchanged. Selected saved boards are restored after originals, with unused names. Newer boards are never overwritten. Already-deleted replacements stay in Deleted unless selected.";
    public const string RestoreOriginalHelp = "Restore the bundled original with its bundled name. Any active saved replacement stays in Saved as name - revised, with a sequence number if needed. Its contents, category and position are unchanged. Already-deleted replacements stay in Deleted.";
    public static string FormatOverwriteBoard(string name, string category) => $"{name} · {category}";
    public static string FormatRestoredNameSuffix(int number) => $" (restored {number})";
    public const string LibraryNewCategoryDrop = AddLibraryCategory;
    public const string LibraryCategoryNameRequired = "Enter a category name of 1–80 characters.";
    public const string LibraryCategoryReorder = "Reorder category";
    public const string LibraryCategoryKeep = "Keep templates in Saved";
    public const string LibraryCategoryDeleteAll = "Delete all templates";
    public const string AiKeyRequirementsLink = "API key setup requirements";
    public const string AiKeyRequirementsHelp = "Open the selected provider's permission documentation. Model discovery requires Models Read; generation requires Model capabilities Request and selected model access.";
    public static string FormatLibraryTemplateCount(int count) => count == 1 ? "1 template" : $"{count} templates";
    public static string FormatCategoryDeleteTitle(string? name) => $"Delete category '{name}'?";
    public static string FormatCategoryDeletion(int count) =>
        $"It contains {count} {(count == 1 ? "board" : "boards")}. Boards will be reassigned to {SavedMessagesHeading}.";
    public const string SaveCategoryAdd = "add";
    public const string LibraryCategoryExists = LibraryCategoryNameExists;
    public const string BundledTemplateTooltip = "bundled";
    public const string LibraryUnsavedChanges = "Library changes are not saved. Retry before exiting; unsaved changes will be lost.";
    public const string RetryLibrarySave = "Retry save";
    public const string DeletedTemplateDetail = "Template";
    public const string MovingSavedBoards = "Moving selected boards…";
    public const string UpdatingSavedRotations = "Updating saved rotations…";
    public const string LoadingRotationPreview = "Loading preview…";
    public const string NoGraphicsAvailable = "no boards are available in this category";
    public const string DeleteSavedMessagesConfirmationTitle = DeleteSavedMessages + "?";
    public const string CancelSelectedPublishes = "Cancel selected publishes";
    public static string FormatCancelPublishConfirmation(int count) => count == 1
        ? CancelSinglePublishConfirmation : $"Cancel the {count} selected publishes?";

    public const string EditLibraryBoard = "edit board";
    public const string DeleteHistoryConfirmationTitle = "Delete history?";
    public const string DeleteHistoryConfirmationHelp = "This permanently removes the selected publishes from history";
    public const string DeleteHistoryItem = "Delete history board";
    public const string NoDeletedItems = "no deleted boards";
    public const string BoardSelectorBusyTooltip = "A board selection change is in progress.";
    public const string BoardSelectorChooseTooltip = "Select a board or the local Playground.";
    public const string BoardSelectorLocalOnlyTooltip = "Only the local Playground is available. Use add board to configure a physical board.";
    public const string DeletedDatePrefix = "deleted: ";
    public const string TemplateWelcomeName = "Warm welcome";
    public const string TemplateWelcomeCategory = "Welcome";
    public const string TemplateWelcomeDescription = "A centered welcome for guests or a visiting team.";
    public const string TemplateBirthdayName = "Birthday greeting";
    public const string TemplateBirthdayCategory = "Celebration";
    public const string TemplateBirthdayDescription = "A simple birthday message ready to personalize.";
    public const string TemplateMeetingName = "Meeting reminder";
    public const string TemplateMeetingCategory = "Office";
    public const string TemplateMeetingDescription = "A concise reminder for a room or team meeting.";
    public const string TemplateReturnName = "Be right back";
    public const string TemplateReturnCategory = "Status";
    public const string TemplateReturnDescription = "A temporary status message with a return prompt.";
    public const string ColorRed = "Red";
    public const string ColorOrange = "Orange";
    public const string ColorYellow = "Yellow";
    public const string ColorGreen = "Green";
    public const string ColorBlue = "Blue";
    public const string ColorViolet = "Violet";
    public const string PlaygroundGuideSelectionTab = "Selection";
    public const string PlaygroundGuideClipboardTab = "Copy/Paste";
    public const string PlaygroundGuideLettersKey = "A – Z";
    public const string PlaygroundGuideDigitsKey = "0 – 9";

    public static string FormatPlaygroundGuideHistoryBody(int capacity) =>
        $"Ctrl+Z undoes the most recent Playground edit.\n\nCtrl+Y redoes the most recently undone Playground edit.\n\nThe Playground remembers up to {capacity} undo states and {capacity} redo states.";

    public static string FormatGraphicApplied(string design) => $"{design} board applied locally.";
    public static string FormatAdvancedEditorLineColumn(int line, int column) => $"Ln {line}, Col {column}";
    private const string PublishedHistoryPrefix = "Published to ";
    public static string FormatPublishedHistoryName(string boardName) => PublishedHistoryPrefix + boardName;
    public static string FormatHistoryDisplayName(string name) => name.StartsWith(PublishedHistoryPrefix, StringComparison.Ordinal)
        ? name[PublishedHistoryPrefix.Length..] : name;
    public static string FormatObservedHistoryName(string boardName) => $"Observed on {boardName}";
    public static string FormatScheduledMessageName(DateTime timestamp) =>
        $"Scheduled {timestamp.ToString(FriendlyDateTimeFormat, System.Globalization.CultureInfo.CurrentCulture)}";
    public static string FormatStartupMissedScheduleAlert(int count) => count == 1
        ? "A scheduled publish is in the past and needs your attention."
        : $"{count} scheduled publishes are in the past and need your attention.";
    public static string FormatMessageSaved(string name) => $"Saved {name}.";
    public static string FormatMessageLoaded(string name) => $"Loaded {name}.";
    public static string FormatSavedMessagesDeleted(int count) => count == 1
        ? "Deleted 1 saved board"
        : $"Deleted {count} saved boards";
    public static string FormatDeleteSavedMessagesConfirmation(int count) =>
        $"Move the {count} selected saved boards to Deleted?";
    public static string FormatDeleteManageItemsConfirmation(int count) =>
        count == 1 ? "Delete the 1 selected board?" :
        $"Delete the {count} selected boards?";
    public static string FormatTemplateApplied(string name) => $"{name} template applied locally";
    public static string FormatLibraryAssetDeleted(string name) => $"Removed {name} from the gallery";
    public static string FormatLibraryAssetRestored(string name) => $"Restored {name} to the gallery";

    #endregion
}
