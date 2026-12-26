namespace VestaHome.Wpf.Resources.Text;

public static partial class AppText
{
    #region Pinned to HA

    public const string NoSavedRotations = "no saved rotations";
    public const string NoRotationsInCategory = "no rotations in this category";
    public const string RotationEdit = "edit rotation";
    public const string RotationOverwriteHeading = "Overwrite existing rotation";
    public const string RotationTab = "Rotations";
    public const string RotationDelete = "delete rotation";
    public const string DeletedRotationsPurgeReview = "Permanently delete the {0} selected rotations? Their saved content cannot be restored. Publication History is retained.";
    public const string RotationDeleteCategory = "remove category";
    public const string RotationLimit = "A rotation supports up to 120 boards and 240 KiB of captured content. Remove boards to continue.";
    public const string RotationHistoryPrevious = "previous";
    public const string RotationHistoryNext = "next";
    public const string Rotations = "Rotations";
    public const string AllRotations = "All Rotations";
    public const string UseInLibrary = "use in library";
    public const string RotationDraftHeading = "A rotation draft is in progress";
    public const string RotationDraftHelp = "Save this draft before opening the selected rotation, or overwrite the draft.";
    public const string RotationSaveHeading = "Save rotation";
    public const string RotationName = "Rotation name";
    public const string RotationNameExists = "A saved rotation with this name already exists";
    public const string RotationRemove = "remove";
    public const string RotationRecordEmpty = "no boards included";
    public const string RotationEmptyCreationHelp = "drag or add at least 2 boards to create a rotation";

    #endregion

    #region WPF only

    public const string RotationEmpty = RotationRecordEmpty + "\n\n" + RotationEmptyCreationHelp;
    public const string RotationCopyToEditor = "copy rotation to editor";
    public const string RotationClearEditor = "clear rotation editor";

    public const string RotationDeliveryGap = "Some rotation publication notifications could not be recovered.";
    public const string SavedLibraryUnavailable = "Saved could not be refreshed.";
    public const string DeletedUnavailable = "Deleted could not be refreshed.";
    public const string DeletedRotationPurgeReviewExpired = "The reviewed rotations or access changed. Select the rotations again to confirm deletion.";
    public const string DeletedDateUnavailable = "date unavailable";
    public const string RotationPurgeReview = "Permanently delete the selected rotation? Its saved content cannot be restored. Publication History is retained.";
    public const string DeleteRotationConfirmation = "Delete the selected rotation?";
    public const string DeleteRotationsConfirmation = "Delete the {0} selected rotations?";
    public const string DeletedRotationsPurgeButton = "Permanently delete rotations";
    public const string RotationConfirm = "confirm";
    public static string FormatRotationCategoryDeletion(int count, string? destination = null, int childCount = 0)
    {
        string parent = destination ?? SavedMessagesHeading;
        string rotations = $"{count} {(count == 1 ? "rotation" : "rotations")}";
        if (childCount == 0) return $"It contains {rotations}. Rotations will be reassigned to {parent}.";
        string children = $"{childCount} {(childCount == 1 ? "subcategory" : "subcategories")}";
        return count == 0 ? $"It contains {children}. Subcategories will move to {parent}."
            : $"It contains {rotations} and {children}. Both will move to {parent}.";
    }
    public const string RotationHistoryPage = "{0}–{1} of {2} acknowledged boards";
    public const string RotationAdd = "add board";
    public const string RotationFrequency = "Rotation Frequency (minutes)";
    public const string RotationDuration = "Duration (minutes)";
    public const string RotationTimingSummary = "Every {0} minutes · {1} minutes total";
    public const string RotationOccurrenceSummary = "{0} · {1} · step {2} · {3} ms";
    public const string RotationUnavailable = "Rotation publishing is unavailable for this target or connection.";
    public const string RotationAcknowledged = "Uncertain rotation acknowledged. Nothing was resent.";
    public const string RotationStarted = "Rotation started.";
    public const string RotationOverrideTitle = "Rotation already running";
    public const string RotationOverrideHelp = "Another user has a rotation running on this board. Override it to publish, or cancel to leave it running.";
    public const string RotationOverride = "override";
    public const string RotationStateActive = "Active";
    public const string RotationStateCompleted = "Completed";
    public const string RotationStateReplaced = "Replaced";
    public const string RotationStateInterrupted = "Interrupted";
    public const string RotationStateUncertain = "Delivery uncertain";
    public const string RotationStateEmpty = "No available boards";
    public const string RotationStateBlocked = "Blocked";
    public const string RotationStateAcknowledged = "Uncertainty acknowledged";
    public const string ScheduleRotationConflict = "Missed: another user's rotation is running on this board.";
    public const string ScheduleOccurrenceConflict = "Missed: another schedule used this time.";
    public const string RotationChanged = "The Library or connection changed. Refresh before continuing.";
    public const string NoDeletedRotations = "no deleted rotations";
    public const string RotationReview = "This change affects another user's rotation. Confirm the reviewed change to continue.";
    public const string RotationHeld = "The original outcome is pending. Check it in the Shared Library before making another change.";
    public const string RotationCategory = "Rotation category";

    #endregion
}
