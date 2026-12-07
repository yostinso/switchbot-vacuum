# Changelog

## 0.6.4

- Shorten the Repair issue for room sensors whose rooms are no longer on the map.
- Full suite: 250 passed on Home Assistant 2026.10.4 / Python 3.14.10 (plus 48 unittest subtests).

## 0.6.3

- Fix duplicate rooms in the area mapping Repair after a restart, and K10+ map refreshes failing with "Vacuum session has not been authorized". At startup the status poll and the room refresh set up the K10+ connection at the same time; one could be handed a connection that was not yet authorized, so the first room refresh failed. Until it was retried, the room list was rebuilt from every room sensor ever created, including rooms from earlier maps, which raised the area mapping Repair with old and new copies of the same rooms. The connection is now set up once, the K10+ room list is saved after every refresh, and the area mapping Repair waits until the vacuum has reported its rooms.
- Add a Repair issue that offers to remove room sensors for rooms that are not on the vacuum's current map, for example after switching maps or redividing rooms in the SwitchBot app. A map with no rooms yet never triggers it.
- Full suite: 250 passed on Home Assistant 2026.10.4 / Python 3.14.10 (plus 48 unittest subtests).

## 0.6.2

- Show the K10+ map when it has no rooms yet, for example after the robot loses its saved map and builds a new one. Previously every map refresh failed and Home Assistant showed no map. The floor plan and dock are drawn, the old rooms are cleared, and room cleaning explains that rooms must first be set up in the SwitchBot app. Rooms appear in Home Assistant after the robot's next map upload once they exist.
- Full suite: 236 passed on Home Assistant 2026.10.4 / Python 3.14.10 (plus 48 unittest subtests).

## 0.6.1

- Fix the K10+ map and room cleaning failing with "Map storage returned HTTP 404" a day after the robot last cleaned. The robot's map package is kept in cloud storage for only one day, so the last downloaded package is now cached (and kept across restarts) for as long as the robot still reports it. If the package has already expired, the error says so, and the map is fetched after the robot's next cleaning run instead of being retried every poll.
- Full suite: 231 passed on Home Assistant 2026.10.4 / Python 3.14.10 (plus 48 unittest subtests).

## 0.6.0

- Support K10+ room cleaning and controls on US (`na1`) and Asia-Pacific (`ap1`) accounts as well as EU, choosing the 360 "botslab" region from the account's SwitchBot host. Verified on a US K10+.
- Report rooms as Home Assistant vacuum segments (S10 and K10+), so they can be mapped to areas and cleaned with `vacuum.clean_area`. A Repairs issue asks to update the mapping when rooms are added or removed.
- Make room sensors diagnostic and disabled by default. On upgrade, existing room sensors stay enabled and an optional Repairs issue offers to disable them.
- Add the K10+ map image: rooms with colours and labels, no-go zones and the dock, rotated to match the SwitchBot app. The map is downloaded again after the robot uploads a new one. A **Last map refresh** diagnostic sensor shows when it last succeeded.
- Draw the K10+ cleaning path, robot position and heading on the map, polling every 15 seconds while the robot is cleaning or returning. A **Last path update** diagnostic sensor shows when new path points last arrived.
- Full suite: 223 passed on Home Assistant 2026.10.4 / Python 3.14.10 (plus 48 unittest subtests).

## 0.5.0

First release of the maintained cgfm fork.

- Merge the current-HA vacuum battery migration and expose a dedicated battery sensor.
- Renew S10 AWS map credentials using the app policy endpoint, keep SDK/TLS initialization off the event loop, persist discovered rooms, and retain the cache on failures.
- Preserve upstream K10+ controls, button/select platforms and privacy fixes.
- Add the authenticated S10 map image, last completed cleaning route and a timestamped last-received pose marker during active tasks.
- Reject overlays for another map and expire stale pose reports; no claim of live docked-position support.
- Use generic entity naming and retain entity unique IDs; include no personal floorplans, credentials, device identifiers or dashboards.
- Update stale test mocks/status expectations to match existing runtime behavior. Full suite: 162 passed on Home Assistant 2026.10.4 / Python 3.14.7 (plus 48 unittest subtests).
