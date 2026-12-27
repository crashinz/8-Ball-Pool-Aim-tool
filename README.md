# 8 Ball Pool Aim Tool

A Windows overlay for studying pool geometry. Compare direct shots with cushion routes, see how a small change in aim affects the first collision, and explore how power and spin change the predicted result.

> [!WARNING]
> **For educational purposes only.** Using aiming assistance or automation in 8 Ball Pool likely violates Miniclip’s rules. Obvious use can attract reports and put your account at serious risk of a **permanent ban**. Less visible use still carries that risk. Keep experiments to offline examples or environments where you have explicit permission. Do not use this tool against other players.
>
> Read Miniclip’s [rules on cheating](https://support.miniclip.com/hc/en-us/articles/360008920154-Using-Mods-Cheats-or-Exploits) and [account ban policy](https://support.miniclip.com/hc/en-us/articles/4404769492497-Banned-accounts).

[Windows downloads](#windows-downloads) · [Features](#features) · [Controls](#controls) · [Source setup](#source-setup) · [Changelog](CHANGELOG.md)

## Windows downloads

**[Download 8 Ball Pool Aim 1.8.322](https://github.com/crashinz/8-Ball-Pool-Aim-tool/releases/latest/download/8-Ball-Pool-Aim-Windows.zip)** · **[Download Exact Measurements Companion 0.10.57](https://github.com/crashinz/8-Ball-Pool-Aim-tool/releases/latest/download/Exact-Measurements-Companion-Windows.zip)**

Windows 10/11, 64-bit. No Python installation, build tools or earlier version required. [Release notes and SHA-256 checksums](https://github.com/crashinz/8-Ball-Pool-Aim-tool/releases/latest).

1. Extract the **Aim** ZIP completely. Keep the `_internal` folder beside `8 Ball Pool Aim.exe` and open that executable.
2. The companion is optional. For Chrome integration, extract the **Companion** ZIP to a permanent folder and follow the [companion setup guide](browser_companion/README.md). It includes the extension and local host 0.26.

## One table, three views

The examples below use the app’s planner with the same fictional layout. Follow the white cue ball **C** toward the red **3**. The other balls are obstacles.

| Direct shot | Two-cushion bank |
|---|---|
| [![Direct path from the cue through the contact circle to send the 3 ball into the top-right pocket](docs/direct.png)](docs/direct.png) | [![Alternative path for the 3 ball off two cushions into the bottom-left pocket](docs/bank.png)](docs/bank.png) |
| The dashed green circle marks where the cue ball’s center needs to be at contact. | The same ball can reach a different pocket by bouncing off the top and right cushions. |

### What happens if the aim changes?

[![Cyan cue path and coral first-hit path with an uncertain crossing marked in orange](docs/contact.png)](docs/contact.png)

**Cyan** traces the cue ball. **Coral** traces the first ball struck. The orange cross marks a possible second contact, where the projected paths become less certain. **Green** in the first two images shows a suggested route. Actual results depend on alignment, ball detection, speed, spin and cushion behavior.

## Features

| Feature | What it does |
|---|---|
| Table alignment | Fits the playing surface, estimates the ball radius and locates ball centers. Manual corrections let you fix a missed marker or identity. |
| Shot planner | Compares direct routes and up to three cushion banks. Checks for obstructions and explains why a direct path may be blocked. |
| Aim preview | Tracks the visible guideline and estimates the first collision, rebounds and possible cue-ball recontacts. |
| Power and spin | Models changes in speed, cue-ball travel, later collisions and stopping positions. Cue profiles let you compare estimates. |
| Shot review | Records a shot locally and lets you compare a prediction with the observed result. |
| Practice tools | Includes opening-break analysis, shot tests, position and safety comparisons, and Lucky Shot guidance. |
| Display controls | Switch between the planner and classic lines. Adjust line color, thickness and opacity, and move the control window independently. |
| Optional automation | Includes target ranking, practice batches and match controls capable of sending real input. These features carry account risk. |

## Controls

<details>
<summary>View the Windows control panel</summary>

<img src="docs/controls.png" alt="Version 1.8.322 control panel with route selection, predicted contact, power and spin settings, and shot review" width="440">

</details>

- **Align + scan** maps a stationary table. Verify every marker before interpreting the predicted path. A missed ball can make a blocked shot look clear.
- **Choose target ball** updates the available routes. Selecting a route shows the intended pocket and contact angle.
- **Edit** lets you reposition markers. **Play** passes clicks through the overlay to the window underneath.
- **Power / spin preview** adds a physical estimate to the geometric guide. The green line alone makes no prediction about shot strength.

## Source setup

For developers who want to build the app from source. Most users can use the Windows downloads above.

1. On 64-bit Windows, install Python 3.12 with the Python launcher.
2. [Download the source](https://github.com/crashinz/8-Ball-Pool-Aim-tool/archive/refs/heads/main.zip) and extract it to a writable folder.
3. Double-click **Build Windows App.cmd**. It creates a virtual environment, installs dependencies and builds the app using PyInstaller and the Windows .NET Framework C# compiler.
4. After a successful build, open **Start Aim Tool.cmd**. Keep the generated `_internal` folder with the executable.

The optional [browser companion](browser_companion/) uses browser debugging and native messaging permissions. Review those permissions and its source before enabling it. The illustrated examples require no browser connection.

Settings and logs are stored under `%LOCALAPPDATA%\8 Ball Pool Aim`. Keep recorded screens, diagnostics and calibration sessions private. Historical checks in the [changelog](CHANGELOG.md) describe the original development environment. The private test recordings are excluded from this source edition.

## Attribution

Based on [Sushang Agnihotri’s original project](https://github.com/Sushang-Agnihotri/8-Ball-Pool-Aim-tool). The original [MIT license](LICENSE) and copyright notice are included. Third-party dependencies retain their respective licenses.

This independent project is not affiliated with or endorsed by Miniclip.
