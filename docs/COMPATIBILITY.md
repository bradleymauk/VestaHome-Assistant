# Compatibility and beta limitations

Release preparation — this is not a completed test matrix.
Unfilled entries are not support promises.

## Version matrix

| Component | Public beta information |
| --- | --- |
| VestaHome Assistant | Planned first public beta: 0.9.0; not announced as available |
| Minimum Home Assistant | To be filled from the qualified candidate |
| Tested Home Assistant release(s) | To be recorded with candidate evidence |
| Tested installation type(s) | To be recorded; other types must be marked untested |
| Desktop browsers | Browser/version and tested desktop zoom/window sizes to be recorded |
| Optional VestaHome Windows client | Compatible release and connection requirements to be recorded |

No Windows client is required for standalone HA use. Connected Windows use is
initially scoped to the local network. Mobile/phone use is outside the supported
frontend scope.

## Hardware and feature matrix

| Area | Intended scope / qualification boundary |
| --- | --- |
| Virtual Playground | No physical board required; exact-candidate UI acceptance still applies |
| Flagship Local API | Publish the verified model, setup, and read/publish/readback results with the release |
| Single Note Local API | Publish a separate verified entry; implementation or simulated tests do not establish physical acceptance |
| Note Array / coordinated multi-board operation | Not advertised as supported in this beta |
| Cloud API | Not advertised as a supported connection method in this beta |
| Standalone HA | Included in release scope; qualify installation and data recovery |
| Connected Windows | Included in release scope; qualify matching versions and lifecycle behavior |
| AI Composer | Separate provider requirements, charges, and privacy disclosure must accompany any shipped feature |
| AI–Integrated | Excluded from this release |

Final public wording must follow the approved candidate's verified scope. Do not
infer support from a model appearing in a development selector or a repository
containing its source.

## Beta expectations

Back up before updates. A beta may contain defects, and a newer data format may
not be readable by an older application. Follow the published update and
recovery instructions instead of replacing individual database files.

Known limitations and release-specific issues belong in the release notes and
linked Issues. The public milestone describes planned work without promising a
delivery date. VestaHome Assistant is a community integration; public availability
does not imply an official Home Assistant quality rating.

[Documentation home](README.md) · [Installation](INSTALLATION.md)
