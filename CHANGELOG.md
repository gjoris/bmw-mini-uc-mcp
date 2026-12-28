# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-28

### Added
- `search_cars`: BMW Premium Selection and MINI Next used cars in Belgium, filtered by brand, model,
  fuel, price, first-registration year, km and postcode + radius, with straight-line distance.
- `get_car`: equipment with heat-pump, tow-hitch (`yes`/`prepared`) and 360°-camera flags, towing
  capacity, net/gross battery kWh, warranty, Car-Pass link and charging data.
- MINI cars also come from the MINI vehicle finder (e.g. young used MINI Next cars at BMW Belgium
  Luxembourg), merged on `vssId` (#3).
- API key read from the bmw.be page config, then the mini.be page, then a built-in fallback (#6);
  weekly `live-check` workflow.
- Scripts: live stdio smoke test, detail-URL check in headless Chrome, distance-filter comparison.

### Changed
- Price, km and year are filtered by the data service; local checks remain as a safety net (#2).
- The service distance filter is used with a 2 km margin, measured to match a full scan (#7).

### Fixed
- MINI detail URLs point to mini.be; BMW detail URLs verified in a browser (#5).
- A tow-hitch preparation is no longer reported as a tow hitch; Parking Assistant Pack
  Professional counts as 360° camera (#1).
- A key that is still rejected after a refresh now gives a clear error.

[Unreleased]: https://github.com/gjoris/bmw-mini-uc-mcp/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/gjoris/bmw-mini-uc-mcp/releases/tag/v1.0.0
