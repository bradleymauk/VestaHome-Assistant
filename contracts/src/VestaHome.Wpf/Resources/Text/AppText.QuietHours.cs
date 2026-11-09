namespace VestaHome.Wpf.Resources.Text;

public static partial class AppText
{
    #region Pinned to HA

    public const string QuietHoursHeading = "Quiet Hours";
    public const string QuietHoursEnabled = "Enable Quiet Hours";
    public const string QuietHoursStart = "Start";
    public const string QuietHoursEnd = "End";
    public const string QuietHoursInvalid = "Enter valid times for every day. Enabled periods must have different start/end times.";

    #endregion

    #region WPF only

    public const string QuietHoursHelp = "Uses the computer's local time zone. An end earlier than the start is the following morning.";
    public const string QuietHoursSaveHelp = "Change the quiet-hours settings and enter valid times before saving.";
    public const string QuietHoursSaved = "Quiet Hours saved.";
    public const string QuietHoursSave = "save quiet hours";
    public const string QuietHoursReset = "restore default times";
    public const string QuietHoursOverride = "Publish once anyway";
    public const string QuietHoursOverrideHelp = "Quiet Hours are active for this physical board. Allow this publish only?";
    public const string ScheduleQuietHoursMissed = "Missed: Quiet Hours prevented publishing.";
    public const string ScheduleInvalidClockMissed = "Missed: this local time does not exist because of the daylight-saving clock change.";
    public const string ScheduleLateMissed = "Missed: the scheduled time passed without delivery.";
    public const string ScheduleLimitReached = "A maximum of 100 active schedules is supported.";

    #endregion
}
