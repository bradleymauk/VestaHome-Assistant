using VestaHome.Core.Graphics;
using VestaHome.Core.Domain;
using VestaHome.Core.Formatting;
using VestaHome.Wpf.Models.Graphics;
using VestaHome.Wpf.Models.Messages;
using VestaHome.Wpf.Resources.Text;

namespace VestaHome.Wpf.Services.Messages;

internal static class PlaygroundAssetCatalog
{
    public static IReadOnlyList<GraphicCategoryOption> CreateGraphicCategories() =>
    [
        new(AppText.Color,
        [
            new(AppText.GraphicColorField, VestaboardGraphicPreset.FullColorSolid, true),
        ]),
        new(AppText.GraphicCategoryBirthday,
        [
            new(AppText.GraphicBirthdayCandle, VestaboardGraphicPreset.BirthdayCandle, true),
            new(AppText.GraphicBirthdayCake, VestaboardGraphicPreset.BirthdayCake, true),
            new(AppText.GraphicBirthdayBalloons, VestaboardGraphicPreset.BirthdayBalloons, false),
        ]),
        new(AppText.GraphicCategorySports,
        [
            new(AppText.GraphicSportsScoreboard, VestaboardGraphicPreset.SportsScoreboard, true),
            new(AppText.GraphicSportsPennant, VestaboardGraphicPreset.SportsPennant, true),
            new(AppText.GraphicSportsFootballField, VestaboardGraphicPreset.SportsFootballField, false),
        ]),
        new(AppText.GraphicCategoryMusic,
        [
            new(AppText.GraphicMusicGuitar, VestaboardGraphicPreset.MusicGuitar, false),
        ]),
        new(AppText.GraphicCategoryHolidays,
        [
            new(AppText.GraphicHolidayTree, VestaboardGraphicPreset.HolidayTree, false),
            new(AppText.GraphicHolidayHeart, VestaboardGraphicPreset.HolidayHeart, true,
                DefaultColor: VestaboardBitValue.Red),
            new(AppText.GraphicHolidayFireworks, VestaboardGraphicPreset.HolidayFireworks, false),
            new(AppText.GraphicHolidayUnitedStatesFlag, VestaboardGraphicPreset.HolidayUnitedStatesFlag, false),
            new(AppText.GraphicHolidayTurkey, VestaboardGraphicPreset.HolidayTurkey, false),
            new(AppText.GraphicHolidayPumpkin, VestaboardGraphicPreset.HolidayPumpkin, false),
            new(AppText.GraphicHolidayWitchHat, VestaboardGraphicPreset.HolidayWitchHat, false),
            new(AppText.GraphicHolidayBlackCat, VestaboardGraphicPreset.HolidayBlackCat, false),
            new(AppText.GraphicHolidayEaster, VestaboardGraphicPreset.HolidayEaster, false),
            new(AppText.GraphicHolidayValentinesDay, VestaboardGraphicPreset.HolidayValentinesDay, false),
        ]),
        new(AppText.GraphicCategoryWeather,
        [
            new(AppText.GraphicWeatherSunny, VestaboardGraphicPreset.WeatherSunny, false),
            new(AppText.GraphicWeatherPartlyCloudy, VestaboardGraphicPreset.WeatherPartlyCloudy, false),
            new(AppText.GraphicWeatherCloudy, VestaboardGraphicPreset.WeatherCloudy, false),
            new(AppText.GraphicWeatherRain, VestaboardGraphicPreset.WeatherRain, false),
            new(AppText.GraphicWeatherThunderstorm, VestaboardGraphicPreset.WeatherThunderstorm, false),
            new(AppText.GraphicWeatherSnow, VestaboardGraphicPreset.WeatherSnow, false),
            new(AppText.GraphicWeatherWindy, VestaboardGraphicPreset.WeatherWindy, false),
        ]),
        new(AppText.GraphicCategoryFood,
        [
            new(AppText.GraphicFoodCoffee, VestaboardGraphicPreset.FoodCoffee, false),
            new(AppText.GraphicFoodWine, VestaboardGraphicPreset.FoodWine, false),
            new(AppText.GraphicFoodBeer, VestaboardGraphicPreset.FoodBeer, false),
            new(AppText.GraphicFoodMargarita, VestaboardGraphicPreset.FoodMargarita, false),
            new(AppText.GraphicFoodCheeseburger, VestaboardGraphicPreset.FoodCheeseburger, false),
        ]),
    ];

    public static IReadOnlyList<GraphicColorOption> CreateGraphicColors() =>
    [
        new(AppText.ColorRed, VestaboardBitValue.Red),
        new(AppText.ColorOrange, VestaboardBitValue.Orange),
        new(AppText.ColorYellow, VestaboardBitValue.Yellow),
        new(AppText.ColorGreen, VestaboardBitValue.Green),
        new(AppText.ColorBlue, VestaboardBitValue.Blue),
        new(AppText.ColorViolet, VestaboardBitValue.Violet),
        new(AppText.ColorWhite, VestaboardBitValue.White),
        new(AppText.ColorBlack, VestaboardBitValue.Black),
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
