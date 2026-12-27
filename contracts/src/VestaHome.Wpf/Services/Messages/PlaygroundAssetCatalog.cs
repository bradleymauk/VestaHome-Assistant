using VestaHome.Core.Domain;
using VestaHome.Core.Formatting;
using VestaHome.Core.Graphics;
using VestaHome.Core.Devices;
using VestaHome.Wpf.Models.Graphics;
using VestaHome.Wpf.Models.Messages;
using VestaHome.Wpf.Resources.Text;

namespace VestaHome.Wpf.Services.Messages;

internal static class PlaygroundAssetCatalog
{
    public static IReadOnlyList<GraphicCategoryOption> CreateGraphicCategories() =>
        BundledGraphicCatalog.Categories.Select(static category => new GraphicCategoryOption(
            CatalogDisplayText.Category(category.Id, category.Name),
            category.Assets.SelectMany(static asset => new[] { asset.DeviceType, VestaboardDeviceType.Note }
                .Select(product => new GraphicPresetOption(CatalogDisplayText.Preset(asset.Preset),
                    asset.Preset, asset.SupportsColor, product, asset.DefaultColor))).ToArray())).ToArray();

    public static IReadOnlyList<GraphicColorOption> CreateGraphicColors() =>
    [
        new(AppText.ColorRed, VestaboardBitValue.Red),
        new(AppText.ColorOrange, VestaboardBitValue.Orange),
        new(AppText.ColorYellow, VestaboardBitValue.Yellow),
        new(AppText.ColorGreen, VestaboardBitValue.Green),
        new(AppText.ColorBlue, VestaboardBitValue.Blue),
        new(AppText.ColorViolet, VestaboardBitValue.Violet),
        new(AppText.ColorWhite, VestaboardBitValue.White),
    ];

    public static IReadOnlyList<MessageTemplateOption> CreateTemplates() =>
    [
        CreateTemplate("warm-welcome", AppText.TemplateWelcomeName, AppText.TemplateWelcomeCategory,
            AppText.TemplateWelcomeDescription, "WELCOME\nWE'RE GLAD YOU'RE HERE"),
        CreateTemplate("birthday-greeting", AppText.TemplateBirthdayName, AppText.TemplateBirthdayCategory,
            AppText.TemplateBirthdayDescription, "HAPPY BIRTHDAY\nHAVE A GREAT DAY"),
        CreateTemplate("meeting-reminder", AppText.TemplateMeetingName, AppText.TemplateMeetingCategory,
            AppText.TemplateMeetingDescription, "TEAM MEETING\nSTARTING SOON"),
        CreateTemplate("be-right-back", AppText.TemplateReturnName, AppText.TemplateReturnCategory,
            AppText.TemplateReturnDescription, "BE RIGHT BACK\nRETURNING AT ____"),
    ];

    private static MessageTemplateOption CreateTemplate(
        string id,
        string name,
        string category,
        string description,
        string text) =>
        new(id, name, category, description, VestaboardTextFormatter.Format(text, new VestaboardTextFormatterOptions
        {
            HorizontalAlignment = VestaboardHorizontalAlignment.Center,
            VerticalAlignment = VestaboardVerticalAlignment.Center,
            UnsupportedCharacterPolicy = UnsupportedCharacterPolicy.AutoReplace,
        }).Message);
}
