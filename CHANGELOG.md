# Changelog

All notable user-facing changes to LIBRA are documented here.

The version remains `1.0.0` throughout the initial development period. Changes are collected under `Unreleased` until the operator explicitly approves the initial public release. Creating or merging pull requests does not itself change the version.

## Unreleased

### Changed
- Removed the separate “本日更新（未来日施行）” section from LIBRA DAILY because the same laws are already listed under their respective effective-date accordions. The “本日施行” section remains.

### Changed
- Clarified the disclaimer wording on user responsibility and operator liability.

### Added
- Added a Japanese terms-of-use page and navigation entry.

### Added
- Independent LIBRA home page.
- LIBRA information and feature guide pages.
- Editorial policy, information-handling, disclaimer, and contact guidance pages.
- Expanded navigation menu.
- Version display in the navigation menu and site footer.

### Improved
- Mobile navigation layering and page navigation.
- Public-facing explanation of LIBRA's purpose and functions.

### Fixed
- Navigation visibility and stacking issues on law detail and mobile views.

## Release policy

- `VERSION` is the canonical version source.
- Keep `VERSION` at `1.0.0` during initial development.
- Do not create a `v1.0.0` Git tag or GitHub Release until the operator explicitly approves the initial public release.
- At approval, review and finalize this changelog, create the `v1.0.0` tag and GitHub Release, and change the site status from initial development to released.
- After the initial release, use Semantic Versioning: MAJOR for incompatible major redesigns, MINOR for new functionality, and PATCH for bug fixes.
