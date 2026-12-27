namespace VestaHome.Wpf.Resources.Text;

public static partial class AppText
{
    #region Pinned to HA

    public const string QuietHoursHeading = "Quiet Hours";
    public const string QuietHoursEnabled = "Enable Quiet Hours";
    public const string QuietHoursStart = "Start";
    public const string QuietHoursEnd = "End";
    public const string QuietHoursInvalid = "Enter valid times for every day. Enabled periods must have different start/end times.";

    public const string QuietHoursHelp = "An end earlier than the start is the following morning.";
    public const string SharedQuietHoursReadOnly = "Only Admin or Home Assistant can change shared Quiet Hours.";
    public const string SharedQuietHoursReview = "Review shared Quiet Hours";
    public const string SharedQuietHoursReviewHelp = "Save this exact weekly policy for connected computers. Existing approved schedules retain their recorded approval. Local standalone Quiet Hours stay unchanged.";
    public const string SharedQuietHoursConfirm = "save shared Quiet Hours";
    public const string SharedQuietHoursPending = "The outcome is not confirmed. Check the original result before making another change. Nothing will be sent again.";
    public const string SharedQuietHoursMissing = "The original result is unavailable. Nothing has been sent again.";
    public const string SharedQuietHoursSession = "Return to the original connection to check this result.";
    public const string SharedQuietHoursSaved = "Shared Quiet Hours saved.";
    public const string SharedQuietHoursDisabled = "Disabled";
    public const string SharedQuietHoursConflict = "Quiet Hours conflict";
    public const string SharedQuietHoursConflictApproved = "Quiet Hours conflict · override approved";
    public const string SharedQuietHoursApproved = "Quiet Hours override approved";
    public const string SharedQuietHoursScheduleTitle = "Approve this schedule during Quiet Hours?";
    public const string SharedQuietHoursApproveSchedule = "approve schedule";

    #endregion

    #region WPF only

    public const string QuietHoursSaveHelp = "Change the quiet-hours settings and enter valid times before saving.";
    public const string QuietHoursSaved = "Quiet Hours saved.";
    public const string QuietHoursSave = "save quiet hours";
    public const string QuietHoursReset = "restore default times";
    public const string QuietHoursOverride = "Publish once anyway";
    public const string QuietHoursOverrideHelp = "Quiet Hours are active for this physical board. Allow this publish only?";
    public const string ScheduleQuietHoursMissed = "Missed: Quiet Hours prevented publishing.";
    public const string ScheduleInvalidClockMissed = "Missed: the selected time was unavailable.";
    public const string ScheduleLateMissed = "Missed: the scheduled time passed without delivery.";
    public const string ScheduleLimitReached = "A maximum of 100 active schedules is supported.";

    #endregion
}
