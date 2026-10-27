using System.IO;

namespace VestaHome.Wpf.Resources.Text;

internal static class AppLinks
{
    public const string SupportEmail = "brad.mauk@outlook.com";

    // BRAD: Publish and approve a Vestaboard-specific public policy before enabling this link.
    public static Uri? PrivacyPolicyUri => null;

    // Release notes become public and channel-aware with ENG-006 packaging.
    public static Uri? ReleaseNotesUri => null;

    // The owner has requested a placeholder until the product page is published.
    public static Uri? HomeAssistantProductPageUri => null;

    public static Uri VestaboardWebsiteUri => new("https://www.vestaboard.com/");

    public static Uri LocalApiTokenRequestUri => new("https://www.vestaboard.com/local-api");

    public static Uri OpenAiApiKeysUri => new("https://platform.openai.com/api-keys");
    public static Uri OpenAiOrganizationUri => new("https://platform.openai.com/settings/organization/general");
    public static Uri OpenAiPermissionsUri => new("https://developers.openai.com/api/docs/guides/rbac");

    public static Uri VestaboardVbmlUri => new("https://docs.vestaboard.com/docs/vbml/introduction/");

    public static Uri VestaboardTemplateGuideUri => new("https://docs.vestaboard.com/docs/vbml/introduction/#dynamic-props");

    public static Uri VestaboardCharacterCodesUri => new("https://docs.vestaboard.com/docs/charactercodes/");

    public static Uri VestaboardMessageEndpointsUri => new("https://docs.vestaboard.com/docs/read-write-api/endpoints/");

    public static string ReadmePath => Path.Combine(AppContext.BaseDirectory, "README.txt");

    public static string ThirdPartyNoticesPath => Path.Combine(AppContext.BaseDirectory, "THIRD-PARTY-NOTICES.txt");
}
