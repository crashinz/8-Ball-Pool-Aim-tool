# Exact Measurements Companion 0.10.57

The optional Windows companion connects Chrome to a local measurement host (version 0.26). The main app works without installing the extension. This download includes both parts of the companion.

**Educational use only.** External assistance and automation can result in a permanent account ban. [Miniclip rules](https://support.miniclip.com/hc/en-us/articles/360008920154-Using-Mods-Cheats-or-Exploits). Keep testing to authorized environments. Do not use against other players.

## Windows setup

1. Extract the entire companion ZIP to a permanent folder. Keep the `extension` folder, `Enable local host.cmd` and `Pool Measurement Host 0.26.exe` together.
2. Review the permissions first. The extension requests debugger, native messaging and active tab access. It can read game state and send input.
3. If you want this integration, run **Enable local host.cmd** once. This registers the host for your Windows user under Chrome’s native messaging settings. It does not install the extension.
4. Open `chrome://extensions` in Chrome, enable **Developer mode**, choose **Load unpacked**, and select the extracted **extension** folder containing `manifest.json`.
5. Verify that Chrome shows version **0.10.57**. If you move the files, repeat registration and load the extension from its new location.

You can disable or remove the extension in Chrome at any time. Removing it does not delete the local files or Windows host registration.

[Project, source and educational examples](https://github.com/crashinz/8-Ball-Pool-Aim-tool)
