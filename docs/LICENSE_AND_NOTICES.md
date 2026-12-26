# Third-party acknowledgements and license status

The planned VestaHome Assistant beta is permanently free for personal and
business use. Original application work is intended to remain proprietary.
Public source visibility is not itself an open-source license or a blanket
redistribution grant.

The final application license and exact-candidate notice inventory are not
approved by this preparation page. No new copyright license is granted here.
Existing platform rights and applicable third-party licenses remain unaffected.

## Independent project and trademarks

VestaHome is an independent community project. It is not affiliated with, endorsed by,
or sponsored by Home Assistant or Vestaboard. Product names, trademarks, and logos
belong to their respective owners. Naming a platform, component, or reference does
not imply sponsorship, certification, or permission to reuse its branding.

## Acknowledgements

- **Home Assistant and its community** provide the platform and host APIs used by this integration.
- **Unicode** provides covered character data. Preserve the bundled [Unicode notice](../custom_components/vestahome/UNICODE-LICENSE.txt) with the material it covers.
- **Pictogrammers / Material Design Icons** provide icon resources used by the wider project. HA-provided icons and any redistributed vector material have different packaging boundaries; preserve the applicable license and attribution for material actually shipped.
- **Other dependency authors** retain their rights and applicable notices. Host-provided Python libraries are not automatically redistributed in this integration's package.

This acknowledgement section is not a complete software bill of materials.
It does not clear substantial third-party examples, artwork, or unresolved
permissions. Required license text and NOTICE material must accompany covered
files; a thank-you or link alone does not replace them.

References: [Unicode terms](https://www.unicode.org/license.txt) and
[Pictogrammers licensing](https://pictogrammers.com/docs/general/license/).

## Covered material and release review

The [runtime inventory](DEPENDENCIES.md#runtime-inventory-for-the-proposed-beta)
identifies the host packages and the development bundle boundary. Check these
files in the release archive as part of the [permissions review](https://github.com/bradleymauk/VestaHome-Assistant/issues/3).

| Material | Review before release |
| --- | --- |
| Unicode data | Keep [the notice](../custom_components/vestahome/UNICODE-LICENSE.txt) with the [hashtag character data](../custom_components/vestahome/hashtag-characters-v1.json) and [case folding data](../custom_components/vestahome/hashtag-casefold-v1.json). |
| Graphics | Verify the [integration icon](../custom_components/vestahome/brand/icon.png), [frontend icon](../custom_components/vestahome/frontend/icon.png) and inline artwork, including [action](../custom_components/vestahome/frontend/action-icons.js) and [Library](../custom_components/vestahome/frontend/library-icons.js) vectors. Review copied artwork separately from icon names resolved by HA. |
| VBML examples | The [Advanced editor samples](../custom_components/vestahome/frontend/official-vbml-sources.js) include a Note example. Confirm redistribution permission and any required notices for each example retained. |

The final beta must include its approved application terms and applicable
third-party notices. The privately prepared legal wording and internal audit
records are not published here as approved terms or clearance.

General licensing questions use
[Discussions](https://github.com/bradleymauk/VestaHome-Assistant/discussions).
Sensitive licensing correspondence may use Brad.mauk@outlook.com.
A request does not itself grant permission.

[Documentation home](README.md) · [Support](../SUPPORT.md)
